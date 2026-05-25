# EML Parser

本地化邮件批量解析与查阅 Web 工具。隐私优先 — 邮件正文与附件**只在本机处理**。

支持 `.eml` / `.zip` / `.rar` / `.7z` / `.tar` / `.tar.gz` / `.tgz` / `.gz`，可一次上传多个文件，嵌套压缩包递归展开（≤ 5 层），中英日各种邮件编码自动兜底。

## 功能一览

- **上传**：拖拽多文件，文件级实时进度（SSE），无后缀邮件内容嗅探兜底
- **列表**：FTS5 全文搜索（主题/发件人/正文）+ 日期/附件/标签筛选 + 全选 + 批量删除/打标签/导出
- **详情**：四种正文视图（完整 / HTML 渲染 / 纯文本 / 原始源码），iframe 沙箱化，远程图默认拦截，cid 内联图自动重写
- **附件**：图片 / PDF 在线预览，单下载 + 批量打包 ZIP + 按邮件归档
- **回收站**：30 天自动清理（可改 7/14/30/90/永久），可恢复，可彻底清除
- **标签**：多标签 + 自定义颜色 + 列表批量打标签 + 按标签筛选
- **设置**：信任域白名单、显示偏好（密度/分页/时区/日期）、重建索引、备份还原、清空数据

## 启动

```bash
# 安装 uv（一次性）
curl -LsSf https://astral.sh/uv/install.sh | sh
export PATH="$HOME/.local/bin:$PATH"

# 后端
uv sync
uv run uvicorn app.main:app --reload

# 前端（另一个终端）
cd web && pnpm install && pnpm dev
```

打开 http://localhost:5173 。

## 测试

```bash
uv run pytest -q
cd web && pnpm tsc --noEmit && pnpm build
```

## 数据迁移到新机器

设置页 → 维护 → "下载备份" → 在新机器上上传到"数据迁移 / 还原"区域，选"替换"模式即可。

## 文档

详细的架构、API、安全约束、视觉规范见 [DEVELOPMENT.md](./DEVELOPMENT.md)。
