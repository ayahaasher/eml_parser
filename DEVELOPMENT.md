# EML Parser — 开发说明文档

本地化邮件批量解析与查阅 Web 工具。隐私优先 — 邮件正文与附件**只在本机处理**。

---

## 1. 启动

需要：Python 3.11+（项目实测在 3.12 上跑），Node 18+，pnpm 8+，[uv](https://docs.astral.sh/uv/)。

```bash
# 一次性安装 uv
curl -LsSf https://astral.sh/uv/install.sh | sh
export PATH="$HOME/.local/bin:$PATH"

# 后端（默认 http://127.0.0.1:8000）
cd /path/to/eml_parser
uv sync
uv run uvicorn app.main:app --reload

# 前端（http://localhost:5173，自动代理 /api → 8000）
cd web
pnpm install
pnpm dev
```

第一次访问 `/upload`，把 `tests/fixtures/sample.zip` 拖进去即可看到 5 封示例邮件。

> 如果 5173 端口被占，Vite 会自动用 5174。`pnpm dev` 输出会提示实际端口。

---

## 2. 目录结构

```
eml_parser/
├── app/                     # FastAPI 后端
│   ├── main.py              # 入口、CORS、SSE registry、trash cleanup loop
│   ├── config.py            # boot 配置（路径、上限），来自 env
│   ├── db.py                # SQLAlchemy engine + WAL + FTS5
│   ├── models.py            # ORM：IngestJob/Mail/Attachment/Tag/MailTag/Setting
│   ├── events.py            # per-job SSE 事件总线（线程安全）
│   ├── routers/             # HTTP 端点
│   │   ├── ingest.py        # POST /api/ingest, GET /api/jobs/{id}, /events
│   │   ├── mails.py         # 列表/详情/搜索/筛选/软删/恢复
│   │   ├── attachments.py   # body.html/full.html/body.txt/raw.eml/附件下载
│   │   ├── export.py        # POST /api/export → tar.gz
│   │   ├── tags.py          # CRUD + attach/detach
│   │   └── admin.py         # stats/settings/rebuild-index/backup/restore/reset
│   ├── services/            # 业务逻辑
│   │   ├── extractor.py     # 解压（zip/rar/7z/tar/gz）+ 嵌套 + 内容嗅探
│   │   ├── parser.py        # eml → ParsedMail（含编码兜底）
│   │   ├── storage.py       # 落盘 + DB + FTS index
│   │   ├── indexer.py       # FTS5 增删 + MATCH 查询
│   │   ├── sanitizer.py     # bleach 清洗 + cid 重写 + 远程图拦截
│   │   └── runtime_config.py # setting 表读写帮手
│   ├── workers/
│   │   └── ingest_worker.py # 后台任务：解压 → 嗅探 → 解析 → 入库
│   └── utils/
│       ├── clock.py         # utcnow() 替代 deprecated datetime.utcnow()
│       ├── hashing.py       # sha256 + short_id
│       └── paths.py         # 安全路径校验 + 哈希分桶目录
├── tests/                   # pytest（54 个测试）
│   ├── conftest.py          # autouse fresh_db fixture
│   ├── _build_fixtures.py   # 生成 tests/fixtures/sample.zip
│   └── test_*.py
├── web/                     # React 前端
│   ├── src/
│   │   ├── App.tsx          # 路由
│   │   ├── layouts/Shell.tsx
│   │   ├── pages/           # Upload / MailList / MailDetail / Trash / Tags / Settings
│   │   ├── components/      # Dropzone / JobProgress / BodyViewer /
│   │   │                    # AttachmentList / ConfirmDialog / TagChip /
│   │   │                    # TagPicker / BulkTagButton / Sidebar
│   │   └── lib/             # api / theme / toast / prefs / useDebounce / useJobEvents / download
│   ├── tailwind.config.js
│   └── vite.config.ts
├── storage/                 # 邮件磁盘存储（运行时生成）
├── tmp/                     # 上传缓存 + 解压工作区（运行时生成）
└── eml_parser.db            # SQLite + WAL（运行时生成）
```

---

## 3. 数据流（上传到列表）

```
┌──────────────────────────────────────────────────────────────────┐
│ 浏览器                                                              │
│   Dropzone → POST /api/ingest (multipart, multiple files)          │
│   立刻拿到 {job_id}，连上 /api/jobs/{id}/events (EventSource)       │
└──────────────────────────────────────────────────────────────────┘
                              ↓
┌──────────────────────────────────────────────────────────────────┐
│ FastAPI (ingest.py)                                                │
│   流式落盘到 tmp/{job_id}/ → 创建 IngestJob (status=pending)        │
│   BackgroundTasks.add_task(run_ingest_job)                         │
└──────────────────────────────────────────────────────────────────┘
                              ↓
┌──────────────────────────────────────────────────────────────────┐
│ Worker (workers/ingest_worker.py)                                  │
│   bus.publish("phase","extract")                                   │
│   for each upload:                                                 │
│     - .eml → 直接进队列                                              │
│     - archive (.zip/.rar/.7z/.tar/.tar.gz/.tgz/.gz)                │
│         → extract_recursive → find_eml_files                       │
│     - 其他 → _looks_like_rfc822 嗅探兜底                             │
│   bus.publish("phase","parse")                                     │
│   for each .eml file:                                              │
│     bus.publish("file","parsing", path=…)                          │
│     parse_eml_bytes → store_mail (DB + 磁盘 + FTS)                  │
│     bus.publish("file","parsed", mail_id=…)                        │
│     bus.publish("progress", parsed=N, total=T)                     │
│   bus.publish("done", ok=…, parsed=N, failed=F)                    │
└──────────────────────────────────────────────────────────────────┘
                              ↓
┌──────────────────────────────────────────────────────────────────┐
│ 浏览器 (useJobEvents.ts)                                            │
│   reducer 把事件折叠成 JobLive 状态                                  │
│   JobProgress 组件渲染脉冲点 / 4 步骤 / 滚动日志                       │
│   done 后 toast "解析完成 [查看邮件库]"                                │
└──────────────────────────────────────────────────────────────────┘
```

---

## 4. 数据模型

```text
ingest_job(id, status, total, parsed, failed, started_at, finished_at, error_log)
mail(id, job_id, source_archive, eml_path, message_id UNIQUE,
     subject, from_addr, from_name, to_addrs_json, cc_addrs_json, bcc_addrs_json,
     date_utc, has_attachments, size_bytes,
     body_text_path, body_html_path, raw_eml_path,
     created_at, deleted_at NULL)               -- 软删
attachment(id, mail_id, filename, content_type, size_bytes, sha256, disk_path,
           is_inline, content_id)
tag(id, name UNIQUE, color)
mail_tag(mail_id, tag_id)
setting(key, value)                              -- 运行时配置
mail_fts(mail_id, subject, from_addr, to_addrs, body_text)  -- FTS5 虚表
```

**关键约束**：
- `mail.message_id` UNIQUE 保证幂等（同邮件多次上传只入一次）
- `mail.deleted_at IS NULL` 是默认列表过滤条件
- 永久删除时同步从 FTS 移除 + 删磁盘目录

**磁盘布局**：`storage/{yyyy-mm}/{mail_id 前 2 位}/{mail_id}/{raw.eml, body.txt, body.html, meta.json, att/<filename>}`

---

## 5. API 一览

成功响应统一信封 `{ok:true, data:...}`。错误是 FastAPI 默认 `{detail:...}`（HTTP 状态码也对）。

### 上传 / 任务
- `POST /api/ingest` — multipart 多文件 → `{job_id}`
- `GET /api/jobs/{id}` — 任务状态快照
- `GET /api/jobs/{id}/events` — SSE 流（事件类型：phase / progress / file / done / error）

### 邮件
- `GET /api/mails?q=&date_from=&date_to=&has_attachment=&tags=1,2&page=&page_size=`
- `GET /api/mails/{id}` — 详情（含 body_text + has_html + tags + attachments）
- `GET /api/mails/{id}/full.html` — 不注入额外样式的 sanitized HTML（"完整"Tab）
- `GET /api/mails/{id}/body.html` — 注入了我们 reset CSS 的 sanitized HTML（"HTML 渲染"Tab）
- `GET /api/mails/{id}/body.txt`
- `GET /api/mails/{id}/raw.eml`
- `DELETE /api/mails {ids:[...]}` — 软删
- `POST /api/mails/restore {ids:[...]}`

### 回收站
- `GET /api/trash`
- `DELETE /api/trash {ids:[...]}` — 永久删（DB + 磁盘 + FTS）
- `POST /api/trash/empty`

### 附件
- `GET /api/attachments/{id}?disposition=attachment|inline`

### 导出
- `POST /api/export {mail_ids:[...]}` — 流式 ZIP

### 标签
- `GET /api/tags`、`POST /api/tags`、`PATCH /api/tags/{id}`、`DELETE /api/tags/{id}`
- `GET /api/mails/{id}/tags`、`POST /api/mails/{id}/tags {tag_id}`、`DELETE /api/mails/{id}/tags/{tag_id}`

### 设置 / 维护
- `GET /api/stats` — 数据统计
- `GET /api/settings` / `PATCH /api/settings` — 运行时配置（保留天数、信任域）
- `POST /api/admin/rebuild-index` — 重建 FTS5
- `POST /api/admin/backup` — 下载 tar.gz（含 db + storage）
- `POST /api/admin/restore` — multipart 上传 tar.gz（form: mode=replace|merge, keep_backup=true|false）
- `POST /api/admin/reset {confirm:"DELETE"}` — 清空所有数据

---

## 6. 安全约束（不要妥协）

| 维度 | 约束 |
|---|---|
| 解压 | max_files=50000 / max_archive_bytes=5 GB / max_single_file_bytes=500 MB / max_depth=5 |
| ZIP slip | 拒绝 `..` 和绝对路径（`utils/paths.py` 的 `is_safe_relpath`） |
| HTML 渲染 | bleach 白名单清洗 + iframe `sandbox="allow-same-origin"`（不开 allow-scripts） |
| 远程图 | 默认把 `<img src>` 改为 `data-src`，前端按钮放回；信任域走 setting 表 |
| cid 内联图 | sanitizer 重写为 `/api/attachments/{id}?disposition=inline` |
| 附件下载 | 强制 `Content-Disposition: attachment; filename*=UTF-8''<encoded>` |
| 备份恢复 | tar 路径穿越检查 + DB schema 校验 + 默认保留 .bak-* 备份 |
| 内容嗅探 | 排除 PDF/ZIP/PNG/JPEG 等 magic bytes，避免误判二进制 |

---

## 7. 测试

54 个 pytest 测试 + 前端 typecheck + build。

```bash
# 后端
uv run pytest -q -W "ignore::DeprecationWarning"

# 前端
cd web
pnpm tsc --noEmit
pnpm build
```

**写新测试时**：
- 不要在测试模块内重复 `fresh_db` fixture，conftest.py 已经 `autouse=True`
- 涉及到 SessionLocal/engine 的代码必须用 `from app import db as dbmod` + `dbmod.SessionLocal()`，不能 `from app.db import SessionLocal`（monkeypatch 不会生效）

**生成示例数据**：
```bash
uv run python -m tests._build_fixtures
# 产出 tests/fixtures/sample.zip（5 封中英日邮件 + 嵌套 zip）
```

---

## 8. 视觉契约（前端）

mockup：`~/.gstack/projects/eml_parser/designs/eml-tool-20260509/mockup.html`（B 方向 / Notion-Doc）。

### 字体
- 正文：`font-sans`（Inter）
- 标题、tag 名：`font-serif`（Source Serif 4）
- 路径、代码、日志：`font-mono`（JetBrains Mono）

### 颜色
- 主色 sky-500，危险 rose-500，成功 emerald-500，提醒 amber-500
- 浅色背景 stone-50 + 卡片 white；深色 zinc-950 + 卡片 zinc-900
- 列表行选中：`border-sky-300 ring-1 ring-sky-100`

### 形状
- 卡片：`rounded-2xl shadow-sm`，hover `shadow-md`
- 按钮：`rounded-full`
- 边框极细：`border border-gray-100 dark:border-zinc-800`

### 浮动操作条
`sticky bottom-6 mt-6 z-20 mx-auto max-w-3xl rounded-full pl-5 pr-2 py-2 shadow-xl`

### 通用组件（必须复用，不要自己写）
- `ConfirmDialog` — 二次确认（图标 + 标题 + body + 预览 + 取消/确认）
- `TagChip` — 7 色调色盘 chip（sky/rose/amber/emerald/violet/indigo/stone）
- `useToast` — 6 秒自动消失，可选撤销按钮
- `usePrefs` — UI 偏好（密度 / 分页 / 时区 / 日期格式）

---

## 9. 配置

### Boot 配置（环境变量，启动后不可改）
| 环境变量 | 默认 | 说明 |
|---|---|---|
| `EML_STORAGE_DIR` | `./storage` | 邮件落盘根目录 |
| `EML_TMP_DIR` | `./tmp` | 上传缓存 + 解压工作区 |
| `EML_DB_PATH` | `./eml_parser.db` | SQLite 文件 |
| `EML_MAX_ARCHIVE_BYTES` | 5 GB | 单次上传上限 |
| `EML_MAX_FILES` | 50000 | 解压总文件数上限 |
| `EML_MAX_SINGLE_FILE_BYTES` | 500 MB | 单文件上限 |
| `EML_MAX_DEPTH` | 5 | 嵌套压缩深度 |
| `EML_TRASH_RETENTION_DAYS` | 30 | 默认保留天数（可在 UI 改） |

### 运行时配置（setting 表，UI 可改）
- `trash_retention_days` — 7/14/30/90/0(永久)
- `trusted_image_domains` — JSON 数组，远程图自动放行的域名

---

## 10. 已知限制 + 候选 backlog

**已知限制**：
- 解压只支持有限格式：zip/rar/7z/tar/tar.gz/tgz/gz；不支持 .msg（Outlook）、.mbox
- 单进程 SQLite，并发 ingest job 共享一把 WAL；MVP 规模够用，万封以上建议改 Postgres
- FTS5 用 unicode61 中文是字符级 tokenize（精度尚可），中文分词搜索精度可换 jieba
- 前端没有 i18n，UI 只有中文
- 备份是全量 tar.gz，没有增量备份

**候选 backlog**（按价值/成本排序）：
1. Outlook .msg 支持（依赖 `extract-msg`）
2. MBOX 格式支持（stdlib `mailbox`）
3. AI 摘要 / 自动打标签（接 LLM；plan 里预留口子）
4. 中文 jieba 分词替换 unicode61
5. 多语言 i18n（i18next）
6. 设置页"邮件保留策略"（按时间/标签自动归档）
7. 增量备份 / S3 后端

---

## 11. 调试技巧

```bash
# 杀掉占用端口的僵尸进程
lsof -tiTCP:8000 -sTCP:LISTEN | xargs -r kill
lsof -tiTCP:5173 -sTCP:LISTEN | xargs -r kill

# 看 SSE 事件流
curl --max-time 10 "http://127.0.0.1:8000/api/jobs/<job_id>/events"

# 看 SQLite 直接查
sqlite3 eml_parser.db "SELECT id, subject, deleted_at FROM mail LIMIT 10"

# 触发回收站清理（默认每 6 小时一次）
uv run python -c "from app.db import SessionLocal; from app.routers.mails import cleanup_expired_trash; db=SessionLocal(); print(cleanup_expired_trash(db))"

# 手动跑一次解析（不走 worker）
uv run python -c "from app.services.parser import parse_eml_file; from pathlib import Path; print(parse_eml_file(Path('path/to.eml')).subject)"
```

---

## 12. 提交规范

- `feat:` 新功能
- `fix:` Bug 修复
- `refactor:` 重构（不改行为）
- `test:` 加/改测试
- `chore:` 构建、依赖、配置
- `docs:` 文档

每完成一个 Phase 提交一次。完成不要靠用 `--no-verify` 跳 hook。
