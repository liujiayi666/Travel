# Travel Copilot

Travel Copilot 是一个面向真实旅行规划场景的全栈 AI Agent 应用，使用 React、FastAPI、PostgreSQL、LangGraph 和 LangChain 构建。项目重点验证 Agent 的工程边界：可观察的执行图、工具与 MCP 调用、结构化输出校验、会话持久化、流式协议、取消与事务一致性。

## 核心能力

- 用户注册、登录、退出和基于 Cookie 的会话恢复
- Conversation 列表、创建、分页历史读取与消息持久化
- LangGraph Concierge Workflow：记忆检索、意图路由、旅行规划和自然语言回答
- LangGraph Travel Planner：需求提取、确定性校验、逐日规划、有限修复和预算冲突处理
- 基于 LangChain 的统一模型边界，支持 DeepSeek 与 GLM
- 天气、地点、预算等应用工具，以及通过 MCP 接入的远程和本地工具
- AG-UI 流式协议：文本增量、工具生命周期、阶段进度和中断
- 显式取消：服务端停止生成，并原子保存用户消息和已生成的部分回答
- 行程预览卡：按日切换时间线、费用摘要、地图标记与地点联动
- 用户级旅行画像与记忆读写，跨 Agent 复用
- 响应式 Chat UI、预算冲突卡片、重试和错误恢复

## 系统架构

```mermaid
flowchart LR
    Browser[React 19 Frontend]
    API[FastAPI Modular Monolith]
    DB[(PostgreSQL)]
    Graph[LangGraph Concierge / Planner]
    LC[LangChain Model Boundary]
    LLM[DeepSeek / GLM]
    Tools[Built-in Tools / MCP]

    Browser -->|REST| API
    Browser -->|AG-UI over SSE| API
    API --> DB
    API --> Graph
    Graph --> LC
    LC --> LLM
    Graph --> Tools
```

后端保持模块化单体结构：

- REST 负责认证和业务资源。
- AG-UI over SSE 负责服务端单向下发。
- LangGraph 负责 Agent 内部编排和执行状态。
- LangChain 负责模型、工具绑定、结构化输出和流式模型调用。
- PostgreSQL 保存用户、Conversation、Message、AgentRun、Trace 和 LangGraph Store 数据。
- Conversation lease 与 token fencing 防止同一会话并发生成和迟到写入。

完整设计与演进记录见 [docs/architecture.md](docs/architecture.md)。

## 技术栈

| 层 | 技术 |
| --- | --- |
| 前端 | React 19、TypeScript、Vite 8、React Router、TanStack Query、Zustand、Zod |
| 前端测试 | Vitest、Testing Library、Storybook |
| 后端 | Python 3.12、FastAPI、SQLAlchemy 2、Alembic、Pydantic |
| Agent | LangGraph、LangChain、AG-UI、DeepSeek / GLM |
| 数据 | PostgreSQL 18、LangGraph Postgres checkpointer/store |
| 工具 | 天气、地点、预算、Amap MCP 与可配置远程 MCP Server |
| 工程 | uv、npm、Docker Compose、Ruff、Pyright、Oxlint |

## 仓库结构

```text
.
├── backend/
│   ├── app/
│   │   ├── agents/          Concierge、Planner、RunRegistry、Trace
│   │   ├── auth/            用户认证与 Session
│   │   ├── conversations/   Conversation、Message、流式 API 与租约
│   │   ├── llm_langchain/   LangChain 模型边界
│   │   ├── memory/          旅行记忆模型、检索与存储
│   │   ├── tools/           应用工具与外部 Provider
│   │   └── main.py          FastAPI 组合根
│   ├── alembic/             数据库迁移
│   ├── config/              MCP 等运行配置
│   ├── tests/
│   └── Dockerfile
├── frontend/
│   ├── src/
│   │   ├── components/      页面组件与设计系统
│   │   ├── data-provider/   REST / AG-UI 数据访问
│   │   ├── hooks/           Chat Runtime 与会话生命周期
│   │   └── store/           客户端状态与纯 reducer
│   └── package.json
├── deploy/                  Compose、环境模板与发布脚本
├── docs/                    架构、部署与设计文档
└── scripts/                 本地质量门禁
```

## 本地启动

### 前置条件

- Python 3.12
- [uv](https://docs.astral.sh/uv/)
- Node.js 24.22.0（见 `frontend/.node-version`）
- Docker 与 Docker Compose

### 1. 配置后端

```bash
cp backend/.env.example backend/.env
```

至少填写所使用 Provider 的 API Key：

```dotenv
LLM_PROVIDER=deepseek
DEEPSEEK_API_KEY=...
```

也可以将 `LLM_PROVIDER` 设置为 `glm` 并配置对应的 `GLM_*` 变量。密钥只保存在本地 `backend/.env`，不要提交到 Git。

### 2. 启动 PostgreSQL

```bash
docker compose up -d db
```

### 3. 安装并启动后端

Amap MCP 依赖独立的 Node.js 运行时：

```bash
cd backend/mcp-runtime/npm
npm ci --omit=dev --ignore-scripts
```

在另一个终端启动后端：

```bash
cd backend
uv sync
uv run alembic upgrade head
uv run uvicorn app.main:app --reload
```

后端默认监听 `http://localhost:8000`。健康检查：

```bash
curl http://localhost:8000/api/healthz
```

### 4. 启动前端

```bash
cd frontend
npm ci
npm run dev
```

打开 `http://localhost:5173`。Vite 会把 `/api` 请求代理到 `http://localhost:8000`。

## 环境配置

本地 `uv run` 默认使用 `CONFIG_SOURCE=dotenv`，只读取 `backend/.env`，不会隐式混合 shell 环境变量。容器和部署环境显式使用 `CONFIG_SOURCE=environment`。

| 变量 | 说明 |
| --- | --- |
| `DATABASE_URL` | 异步 PostgreSQL 连接 URL |
| `FRONTEND_ORIGIN` | 允许的浏览器 Origin，用于 CORS 和写请求来源校验 |
| `LLM_PROVIDER` | `deepseek` 或 `glm` |
| `DEEPSEEK_API_KEY` / `GLM_API_KEY` | 模型服务密钥 |
| `DEEPSEEK_MODEL` / `GLM_MODEL` | 模型名称 |
| `*_BASE_URL` | Provider API 地址 |
| `AMAP_MAPS_API_KEY` | 内置高德 MCP Server 使用的 Web 服务 Key |
| `LANGSMITH_*` | 可选的 LangSmith tracing 配置 |

完整模板见 [backend/.env.example](backend/.env.example)。部署环境模板位于 `deploy/env/`。

## Chat Runtime 与取消语义

一次发送由客户端 ChatRun 和服务端 AgentRun 共同描述：

```text
creating-conversation → awaiting-send → sending → syncing-history
                                          ├─ awaiting-input
                                          ├─ cancelling → cancelled
                                          ├─ sync-failed
                                          └─ failed
```

- 前端 Store 只保存 `runsById` 和 `dispatch(command)`。
- 状态迁移集中在纯 reducer；AG-UI 事件先由纯 mapper 转为领域 effect。
- 网络、缓存和 `AbortController` 生命周期由 `useAgentChat` 等 hooks 管理。
- 用户点击 Stop 时，前端调用显式取消 API；`RunRegistry` 找到当前进程中的执行任务并取消。
- 服务端在一个事务中保存 user Message、已生成的部分 assistant Message、AgentRun 取消状态，并释放 Conversation lease。
- cancelled assistant 会在历史中保留并标记，但默认不进入后续 LLM 上下文。
- 普通网络断开不等同于用户 Stop，避免把临时 partial 误当成明确取消。

当前 `RunRegistry` 是进程内实现，适用于当前单 API 实例部署。多副本或 `uvicorn --workers N` 部署前，需要将取消协调升级为跨进程机制。进程崩溃时尚未落库的部分文本无法恢复。

## 测试与质量检查

启用仓库 quality hooks：

```bash
git config core.hooksPath .githooks
```

完整门禁：

```bash
docker compose up -d db
./scripts/check.sh full
```

快速检查（不运行 PostgreSQL 后端测试）：

```bash
./scripts/check.sh quick
```

分项执行：

```bash
cd backend
uv run ruff format --check .
uv run ruff check .
uv run pyright app tests
uv run pytest
```

```bash
cd frontend
npm run lint
npm test
npm run build
```

测试使用隔离数据库 `travel_test`，不会连接开发或生产数据库。

## 部署

部署目标为 Docker Compose + Caddy 的同域结构，FastAPI 和 PostgreSQL 不直接暴露公网端口。镜像由 GitHub Actions 发布，服务器使用不可变 SHA tag 或 digest 部署。

部署流程、环境隔离、数据库备份与发布命令见 [docs/deploy.md](docs/deploy.md)。

## 文档

- [架构与路线图](docs/architecture.md)
- [当前进度与工程记录](PROGRESS.md)
- [部署手册](docs/deploy.md)
- [本地高德 MCP](docs/local-amap-mcp.md)
- [设计系统](docs/design-system.md)

## 当前边界

- 单 API 进程内的 RunRegistry，不支持多副本取消协调
- 不含机票/酒店预订、支付或高风险自动执行工具
- 不含文件上传、Trip 协作和 WebSocket
- RAG、长期记忆治理和高级上下文压缩仍在后续路线中
