# EML Parser

**本地化邮件批量解析与查阅工具** — 把一堆 `.eml` 或一整个邮件压缩包扔进去，秒级得到一个可搜索、可筛选、可标签化的私人邮件库。所有数据只在本机处理，不出网。

> 适合场景：邮件归档迁移、调查取证、客户往来回溯、跨年度合同检索。

## 为什么选它

- **零云端依赖** — 邮件正文、附件、索引，全部留在本地磁盘，断网也能用
- **格式通吃** — `.eml` 直读，压缩包递归解压（≤ 5 层）：`.zip` / `.rar` / `.7z` / `.tar` / `.tar.gz` / `.tgz` / `.gz`，无后缀文件靠 magic bytes 嗅探兜底
- **国际化编码不翻车** — 中英日邮件主题/正文常见编码自动识别，乱码邮件也能解出来
- **FTS5 全文搜索** — 主题、发件人、正文统一索引，毫秒级返回；支持日期、附件、标签复合筛选
- **安全的 HTML 渲染** — bleach 白名单清洗 + iframe 沙箱 + 远程图默认拦截 + cid 内联图自动重写，看再可疑的钓鱼邮件也不会出事
- **批量操作齐全** — 全选 → 删除 / 打标签 / 导出（流式打包 ZIP，按邮件归档）
- **回收站** — 软删 30 天可恢复（保留期 7/14/30/90/永久 可改），永久删同步清磁盘和索引
- **一键迁移** — 设置页"下载备份"出 `.tar.gz`，新机器上传即恢复，含数据库 + 全部附件

## 启动

需要：Python 3.11+ · Node 18+ · pnpm 8+ · [uv](https://docs.astral.sh/uv/)

```bash
# 一次性安装 uv
curl -LsSf https://astral.sh/uv/install.sh | sh
export PATH="$HOME/.local/bin:$PATH"

# 启动前后端（自动装依赖、初始化 .env、检查端口）
./start.sh
```

打开 http://localhost:5173 即可使用。

### start.sh 命令

```bash
./start.sh                    # 启动（默认 8000 + 5173）
./start.sh -b 9000 -f 3000    # 自定义端口
./start.sh stop               # 停止本项目并清理 tmp 残留
./start.sh restart            # 重启
./start.sh -h                 # 查看帮助
```

环境变量 `EML_PORT` / `WEB_PORT` 等价于 `-b` / `-f`。脚本只回收本项目自己的旧实例，不会误杀其他项目占用同端口的进程。

第一次访问 `/upload`，把 `tests/fixtures/sample.zip` 拖进去即可看到示例邮件。

## 测试

```bash
uv run pytest -q
cd web && pnpm tsc --noEmit && pnpm build
```

## 技术栈

后端 FastAPI + SQLAlchemy + SQLite (FTS5/WAL)，前端 React + Vite + Tailwind。

## 文档

架构、API、数据流、安全约束、视觉规范见 [DEVELOPMENT.md](./DEVELOPMENT.md)。
