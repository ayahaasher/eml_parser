#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")" && pwd)"

usage() {
  cat <<EOF
用法: start.sh [start|stop|restart] [-b <port>] [-f <port>] [-h]

子命令:
  start     启动前后端 (默认)
  stop      停止本项目的前后端，并清理 tmp 残留
  restart   等价于 stop && start

选项:
  -b  后端端口 (默认: 8000, 环境变量 EML_PORT)
  -f  前端端口 (默认: 5173, 环境变量 WEB_PORT)
  -h  帮助

示例:
  start.sh                  # 启动 8000 + 5173
  start.sh -b 9000          # 后端用 9000
  start.sh stop             # 停止并清理残留
  start.sh restart -b 9000  # 重启并改后端端口
  EML_PORT=9000 start.sh    # 环境变量也可以
EOF
  exit 0
}

# --- 子命令 ---
ACTION="start"
case "${1:-}" in
  start|stop|restart) ACTION="$1"; shift ;;
esac

BACKEND_PORT="${EML_PORT:-8000}"
FRONTEND_PORT="${WEB_PORT:-5173}"

while getopts "b:f:h" opt; do
  case $opt in
    b) BACKEND_PORT="$OPTARG" ;;
    f) FRONTEND_PORT="$OPTARG" ;;
    h) usage ;;
    *) usage ;;
  esac
done

# --- helpers ---
dim()   { printf '\033[2m%s\033[0m\n' "$*"; }
green() { printf '\033[32m%s\033[0m\n' "$*"; }
warn()  { printf '\033[33m%s\033[0m\n' "$*"; }
die()   { printf '\033[31m%s\033[0m\n' "$*" >&2; exit 1; }

pid_cmdline() { ps -p "$1" -o command= 2>/dev/null || true; }

is_our_backend() {
  local cmd; cmd=$(pid_cmdline "$1")
  [[ "$cmd" == *"app.main:app"* ]]
}
is_our_frontend() {
  local cmd; cmd=$(pid_cmdline "$1")
  [[ "$cmd" == *"vite"* && ( "$cmd" == *"$ROOT/web"* || "$cmd" == *"eml_parser/web"* ) ]]
}

# 通过命令行匹配找出我们项目的所有 PID（不依赖端口，用户改过端口也能找到）
find_our_pids() {
  local kind="$1" pid
  while IFS= read -r pid; do
    [ -z "$pid" ] && continue
    if [ "$kind" = "backend" ] && is_our_backend "$pid"; then echo "$pid"
    elif [ "$kind" = "frontend" ] && is_our_frontend "$pid"; then echo "$pid"
    fi
  done < <(pgrep -f "app.main:app|vite" 2>/dev/null || true)
}

stop_pid() {
  local pid="$1" label="$2"
  kill "$pid" 2>/dev/null || true
  for _ in 1 2 3 4 5 6 7 8 9 10; do
    kill -0 "$pid" 2>/dev/null || { dim "  $label pid=$pid 已退出"; return 0; }
    sleep 0.3
  done
  warn "  $label pid=$pid 未响应 SIGTERM，强制 SIGKILL"
  kill -9 "$pid" 2>/dev/null || true
}

do_stop() {
  green "停止本项目的服务..."
  local found=0 pid
  for pid in $(find_our_pids backend); do
    found=1; stop_pid "$pid" "后端"
  done
  for pid in $(find_our_pids frontend); do
    found=1; stop_pid "$pid" "前端"
  done
  [ "$found" -eq 0 ] && dim "  没有运行中的 eml_parser 实例"

  # 清理 tmp 残留：删子目录（job 工作目录、restore-*），保留文件（备份等）
  if [ -d "$ROOT/tmp" ]; then
    local n=0
    while IFS= read -r -d '' d; do
      rm -rf "$d" && n=$((n+1))
    done < <(find "$ROOT/tmp" -mindepth 1 -maxdepth 1 -type d -print0 2>/dev/null)
    [ "$n" -gt 0 ] && green "已清理 tmp 子目录 $n 个" || dim "tmp 无残留子目录"
  fi
}

# --- 仅 stop 模式: 执行后退出 ---
if [ "$ACTION" = "stop" ]; then
  do_stop
  exit 0
fi

# --- start / restart 路径 ---

# --- validate ports ---
valid_port() {
  case "$1" in
    ''|*[!0-9]*) return 1 ;;
  esac
  [ "$1" -ge 1 ] && [ "$1" -le 65535 ]
}
valid_port "$BACKEND_PORT"  || die "后端端口非法: '$BACKEND_PORT' (1-65535)"
valid_port "$FRONTEND_PORT" || die "前端端口非法: '$FRONTEND_PORT' (1-65535)"
[ "$BACKEND_PORT" = "$FRONTEND_PORT" ] && die "前后端端口不能相同: $BACKEND_PORT"

# restart: 先停再起
if [ "$ACTION" = "restart" ]; then
  do_stop
fi

cleanup() {
  dim "shutting down..."
  [ -n "${BACKEND_PID:-}" ] && kill "$BACKEND_PID" 2>/dev/null || true
  [ -n "${FRONTEND_PID:-}" ] && kill "$FRONTEND_PID" 2>/dev/null || true
  wait 2>/dev/null
  dim "bye."
}
trap cleanup EXIT INT TERM

# --- prerequisites ---
command -v uv    >/dev/null 2>&1 || die "需要 uv，安装：curl -LsSf https://astral.sh/uv/install.sh | sh"
command -v pnpm  >/dev/null 2>&1 || die "需要 pnpm，安装：npm i -g pnpm"

# --- .env ---
if [ ! -f "$ROOT/.env" ]; then
  cp "$ROOT/.env.example" "$ROOT/.env"
  green "已从 .env.example 创建 .env"
fi

# --- deps ---
dim "后端依赖检查..."
cd "$ROOT"
uv sync --quiet 2>/dev/null || uv sync

cd "$ROOT/web"
dim "前端依赖检查..."
pnpm install --silent 2>/dev/null || pnpm install

cd "$ROOT"

# --- preflight: 端口占用检查 ---
# 只回收上次 eml_parser 自己留下的进程；其他项目的进程一律保留并要求换端口。
port_pid() { lsof -tiTCP:"$1" -sTCP:LISTEN 2>/dev/null | head -1 || true; }

ensure_port_free() {
  local port="$1" role="$2" check="$3" pid cmd
  pid=$(port_pid "$port")
  [ -z "$pid" ] && return 0
  cmd=$(pid_cmdline "$pid")
  if "$check" "$pid"; then
    warn "$role 端口 $port 被旧实例占用 (pid $pid)，回收..."
    kill "$pid" 2>/dev/null || true
    for _ in 1 2 3 4 5; do
      sleep 0.4
      [ -z "$(port_pid "$port")" ] && return 0
    done
    die "无法释放端口 $port (pid $pid)，请手动处理"
  fi
  die "$role 端口 $port 已被其他进程占用 (pid $pid): $cmd
请用 -b/-f 指定其他端口，例如: $0 -b $((port+1)) -f $((FRONTEND_PORT+1))"
}

ensure_port_free "$BACKEND_PORT"  "后端" is_our_backend
ensure_port_free "$FRONTEND_PORT" "前端" is_our_frontend

# vite.config.ts 读这两个变量，前后端代理才能对齐
export EML_PORT="$BACKEND_PORT"
export WEB_PORT="$FRONTEND_PORT"

# --- start ---
green "启动后端 → http://127.0.0.1:$BACKEND_PORT"
uv run uvicorn app.main:app --host 127.0.0.1 --port "$BACKEND_PORT" --reload &
BACKEND_PID=$!

green "启动前端 → http://localhost:$FRONTEND_PORT"
cd "$ROOT/web"
pnpm dev --port "$FRONTEND_PORT" &
FRONTEND_PID=$!

dim "后端 pid=$BACKEND_PID  前端 pid=$FRONTEND_PID"
dim "按 Ctrl-C 停止所有服务"

wait
