# Travel Copilot

AI 旅行助手学习项目（React 19 + FastAPI + PostgreSQL）。

- 架构与路线图：[docs/architecture.md](docs/architecture.md)
- 当前进度：[PROGRESS.md](PROGRESS.md)

## 启动

```bash
docker compose up -d db                               # PostgreSQL
cd backend && uv sync && uv run uvicorn app.main:app --reload
cd frontend && npm install && npm run dev
```

打开 http://localhost:5173 ，页面应显示后端与数据库健康状态。

## 本地检查

启用仓库内的 Git hooks：

```bash
git config core.hooksPath .githooks
```

`pre-commit` 会检查 Ruff、前端 lint、前端单测和 production build。`pre-push` 还会要求 PostgreSQL 已启动，并运行后端完整 pytest：

```bash
docker compose up -d db
./scripts/check.sh full
```

## Windows

Git hooks 使用仓库内的 shell 脚本。Windows 上请用 Git Bash（Git for Windows 自带）或 WSL 执行 Git 操作：

```bash
git config core.hooksPath .githooks
cd frontend && npm install
```

如果要手动执行格式化或检查脚本，同样在 Git Bash 中运行：

```bash
./scripts/format-staged.sh
./scripts/check.sh quick
```
