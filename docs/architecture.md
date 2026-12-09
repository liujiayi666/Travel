# Travel Copilot MVP 架构与学习计划

> 版本：0.5
>
> 目标：通过一个可实际运行的 AI 旅行助手转向 AI Agent 工程。下一步直接建设 LangGraph Travel Planner Agent V1；现有手写 Agent 只作为短期回退路径，V1 完成主链路切换后删除。

## 1. 项目定位

这个项目首先是一个学习型 MVP，其次才是完整旅游产品。设计时遵循以下原则：

1. 使用真实业务场景承载技术，不为了展示技术强行增加功能。
2. 先完成最小纵向切片，再建立 Agent core 与 eval，之后加入 SSE、文件上传和 WebSocket。
3. 第一版采用模块化单体，不拆微服务。
4. 所有性能优化都要有指标、测量结果和明确瓶颈，不追求抽象的“性能最佳”。
5. AI Provider、文件存储等外部系统通过稳定的内部接口隔离，避免业务代码与供应商 API 紧耦合。
6. 学习路径采用“手写建立心智模型 → 框架替换通用基础设施 → 保留业务与安全边界”；框架是降低长期维护成本的工具，不是最终目标，也不因已投入实现而拒绝替换。

Planner 入口先做轻量的旅行规划意图判定。只有明确询问或继续补充行程规划时才执行 LangGraph 规划图；问候、无关问题或简单确认只返回简短能力说明，不触发需求提取和逐日生成。该门禁输出单个布尔结果，是服务入口而不是 Graph State 字段，避免把非规划会话扩散到业务图。

## 2. 用户与核心场景

目标用户是希望规划一次旅行的个人或同行小组。

### 2.1 MVP 功能

- 注册、登录、退出并恢复登录状态。
- 创建旅行计划：目的地、日期、预算、人数和兴趣。
- 与 AI 旅行助手对话。
- 实时看到 AI 文本输出和工具执行状态。
- 将 AI 建议保存为结构化日程。
- 上传机票、酒店订单、PDF 攻略和图片。
- 在时间线和地图中查看行程。
- 分享旅行计划，邀请同行者参与讨论和投票。

### 2.2 暂不实现

- 真实机票或酒店预订。
- 支付。
- 自动购买或代表用户执行高风险操作。
- 多 Agent 自主协作。
- 微服务、Kubernetes 和复杂消息中间件。
- 大规模推荐系统。

## 3. 推荐技术栈

### 3.1 前端

- React 19 + TypeScript + Vite
- React Router：页面路由
- TanStack Query：服务端状态、缓存、失效和重试
- Zod：表单及 API 边界运行时验证
- Tailwind CSS 或 CSS Modules：样式
- MapLibre GL JS：地图展示
- Vitest + React Testing Library：单元与组件测试
- Mock Service Worker（MSW）：模拟 REST、错误和流式响应
- Playwright：端到端测试

状态使用原则：

- 局部交互状态优先使用 `useState` / `useReducer`。
- 服务端数据交给 TanStack Query。
- URL 可表达的筛选条件放入 URL。
- 只有出现真正复杂的跨页面客户端状态时才引入 Zustand。

### 3.2 后端

- Python 3.12
- FastAPI：REST、SSE、WebSocket 和 OpenAPI
- Pydantic：请求、响应和 Agent 工具参数验证
- SQLAlchemy 2：数据访问
- Alembic：数据库迁移
- PostgreSQL：业务数据
- OpenAI Python SDK：LLM 调用；DeepSeek、GLM、OpenAI 走 Responses API，Gemini 走 Chat Completions（base_url + model 从环境变量读取）
- LangGraph：Travel Planner V1 的工作流编排与执行状态，已安装，自 G1 开始使用；不替代 Provider、Tool/MCP、业务数据库或 SSE 协议
- pytest：后端测试

### 3.3 本地基础设施

- Docker Compose：统一启动依赖服务
- PostgreSQL：关系型数据
- MinIO：本地 S3 兼容对象存储
- Redis：仅在需要后台任务、跨实例广播或可恢复任务后加入
- Caddy 或 Nginx：后期用于同域反向代理和 TLS

## 4. 总体架构

```mermaid
flowchart LR
    Browser[React Browser App]
    API[FastAPI Modular Monolith]
    DB[(PostgreSQL)]
    Storage[MinIO / S3]
    Agent[Agent V1<br/>LangGraph]
    LLM[DeepSeek / GLM / Gemini API]
    Tools[Weather / Places / Itinerary Tools]

    Browser -->|REST| API
    Browser -->|SSE AI Stream| API
    Browser <-->|WebSocket Collaboration| API
    Browser -->|Presigned Upload| Storage
    API --> DB
    API --> Storage
    API --> Agent
    Agent --> LLM
    Agent --> Tools
```

推荐使用同一站点入口：

```text
https://travel.example.com/       前端页面
https://travel.example.com/api/*  FastAPI
https://travel.example.com/ws/*   WebSocket
```

同域部署可显著简化 Cookie、CORS、CSRF 和本地开发配置。

## 5. 前端模块划分

```text
src/
  app/                 应用入口、Provider、Router
  layouts/             固定应用布局、Sidebar、Content
  routes/              路由页面
  features/
    auth/               登录与用户状态
    trips/              旅行 CRUD
    chat/               消息列表、输入与流处理
    itinerary/          结构化行程
    attachments/        文件上传
    collaboration/      WebSocket 协作
  entities/             User、Trip、Message 等领域类型
  shared/
    api/                HTTP client、生成的 OpenAPI 类型
    components/         通用 UI 组件
    lib/                SSE parser、格式化、错误处理
```

不要让组件直接调用 LLM Provider、拼接数据库结构或解析供应商原始事件。组件只消费应用自己的 API 和领域事件。

## 6. 后端模块划分

```text
app/
  main.py               FastAPI 入口和中间件
  core/                 配置、安全、日志、数据库
  auth/                 用户、密码、Session
  trips/                旅行与成员权限
  conversations/        对话、消息和 Agent Run
  itinerary/            结构化行程
  attachments/          文件元数据和对象存储
  collaboration/        WebSocket 房间
  agent/
    orchestrator.py     现有 Agent Loop，仅短期回退，切换后删除
    context.py          可信请求级运行上下文
    events.py           应用内部 Agent 事件
    tools/              Weather、Places、Save Itinerary
  planner/              Travel Planner V1：State、Node、Graph 与领域规则
  llm/
    contracts.py        应用自己的 LLM 请求/响应协议
    structured_schema.py
                        JSON Schema 的 strict 兼容转换
    openai_compatible_provider.py
                        Gemini Chat Completions 适配层，也兼容其他 Chat endpoint
    openai_responses_provider.py
                        DeepSeek / GLM / OpenAI Responses Item、工具与结构化输出适配层
```

API 层负责 HTTP；Service 层负责业务规则、所有权、并发租约和最终消息持久化；Repository 或数据访问层负责数据库；Provider 层负责外部模型服务；LangGraph 只负责一次规划任务内的编排和执行状态。不要把所有逻辑放进 FastAPI route function，也不要把 LangGraph State 当作业务数据库。

`backend/langgraph.json` 是 LangGraph CLI 的本地图形调试入口，不属于 Python 应用包。

## 7. 通信协议选择

| 场景 | 协议 | 原因 |
| --- | --- | --- |
| 登录、旅行 CRUD、消息历史 | REST | 标准的一问一答模型 |
| AI 文本和工具状态 | SSE | 服务端单向持续推送，基于普通 HTTP |
| 在线状态、同行讨论、投票 | WebSocket | 客户端和服务端都需主动发送消息 |
| 文件本体 | MinIO/S3 Presigned URL | 避免大文件经过 API 服务 |
| 文件元数据 | REST | 普通结构化数据 |

### 7.1 SSE 与“流式渲染”

这里的流式渲染指 AI token 到达后逐步更新界面，不等同于 React SSR 的 HTML Streaming。

建议事件协议：

```text
run.started
text.delta
tool.started
tool.completed
artifact.updated
run.completed
run.failed
heartbeat
```

事件示例：

```text
event: text.delta
id: 42
data: {"runId":"run_123","messageId":"msg_456","delta":"东京"}

```

前端处理原则：

- 使用应用级 `AbortController` registry 支持显式停止生成；Controller 属于 ChatRun，不随 `ChatSession` 组件卸载而销毁。
- 切换 Conversation 或浏览器标签页不取消生成；用户切走后，ChatRun 继续接收事件并更新全局运行状态，返回原 Conversation 时恢复展示。
- 只有用户显式 Stop 或浏览器连接真正断开时，才终止当前客户端流并让后端取消上游 LLM 请求。
- 退出或切换账号只清理客户端用户、缓存和 ChatRun；已经建立的旧账号 stream 可以自然结束，但不能向新账号 UI/缓存写入。批量终止这些后台 stream 是节省 Provider 成本的后续优化，不是 A8 的正确性前置。
- React 组件卸载只表示当前 UI 不再订阅某个 Conversation，不代表用户取消了生成，不能据此自动 abort。
- 不要每个字符触发一次整棵组件树更新。
- 将 delta 放入 buffer，每个动画帧或每 30–50ms 合并提交。
- 使用稳定的 `messageId` 更新单条消息。
- 区分 transport error、Agent error 和 tool error。
- 关闭或刷新整个浏览器页面时，浏览器会断开连接；后端必须把 disconnect 传播为上游 LLM 请求取消。

A8 学习级 baseline 的 Stop 语义是“客户端冻结、服务端丢弃”：

- 用户点击 Stop 后，客户端保留已经显示的用户消息和已收到的增量文本，不把整页回滚，也不刷新完整历史。
- 服务端只在完整生成成功后持久化本轮 user/assistant 消息；中途取消或断开不会保存半轮 exchange。
- 取消后的临时文本属于当前客户端 ChatRun，刷新页面后消失；再次发送新消息时也会被新 run 替换。

后续需要“完整刷新后仍保留 stopped exchange”时，再引入显式取消握手：Message 增加 completed/cancelled 状态，SSE 增加 `run.cancelled`，新增 `POST /api/runs/{runId}/cancel` 和活跃 Run registry，由服务端原子保存 user 与 partial assistant。该优化不属于当前 A8 baseline。

A7.4.1 的正常完成路径直接消费 `run.completed` 中持久化的 user/assistant Message，并按 ID 合并到 infinite query 缓存；streaming 文本仍只属于 ChatRun，确认 `run.completed` 后才进入服务端状态缓存。正常发送不重新 GET 完整历史；仅缓存应用失败时保留同步失败提示，并通过显式重试重新读取服务端历史。

### 7.2 WebSocket 的真实用途

第一版 AI 输出不用 WebSocket。WebSocket 放在协作功能：

- 用户加入或离开 Trip 房间。
- 在线成员状态。
- 同行者对景点投票。
- 行程修改广播。
- 短暂断线后的重连和状态恢复。

## 8. AI Agent 设计

简单 LLM 调用是：用户输入 → LLM 文本输出。

Agent 循环是：

```text
用户输入
→ LLM 决定是否调用工具
→ 后端验证工具名和参数
→ 执行工具
→ 将工具结果返回 LLM
→ LLM 决定继续调用或生成最终回答
```

Agent 形成后逐步接入以下工具，不要求一次做满：

```text
search_places(destination, interests)
get_weather(destination, date_range)
save_itinerary_item(trip_id, item)
```

每个工具必须具备：

- Pydantic 输入 Schema。
- 明确返回结构。
- 从服务端认证上下文取得用户身份，不接受模型声明的 `userId`。
- 仅在工具访问 Trip 资源时检查成员权限；非成员访问统一表现为资源不存在。
- 超时、重试边界和错误映射。
- 结构化日志。
- 修改数据前的用户确认。

Agent 运行必须限制最大步骤数、总时长、token 和成本。LLM API Key 只存后端环境变量，不能进入浏览器或日志。

供应商隔离建议：

```python
class LlmProvider(Protocol):
    async def complete(self, request: LlmRequest) -> LlmResponse: ...
```

第一阶段先使用非流式 `complete()`；需要流式输出时再增加 `stream()`。业务层消费自己的请求、响应与 Agent 事件，而不是直接依赖任一供应商的原始 event 类型。DeepSeek、GLM 与 Gemini 的差异收敛在 Provider 适配层。

### 8.1 A9.1 单工具闭环架构

A9.1 只实现一个有边界的单工具闭环，不提前引入通用 Agent loop。分层为：

```text
Conversation Service
  负责所有权、lease、历史读取、defer/事务和最终 Message 持久化
        ↓
Agent Orchestrator
  负责至多 1 次工具提议、1 次工具执行和 2 次 LLM 调用
        ↓
LlmProvider                    ToolRegistry / Tool
  供应商协议归一化               参数 Schema、执行、timeout、结构化结果
        ↓                              ↓
DeepSeek / GLM / Gemini        Open-Meteo（测试中替换为 fake client）
```

推荐文件边界：

```text
app/
  agent/
    contracts.py            ToolDefinition、ToolCall、ToolResult
    orchestrator.py         单工具闭环，不依赖供应商 SDK
    tools/
      base.py               Tool Protocol 与只读工具边界
      registry.py           工具白名单
      weather.py            天气输入 Schema、结构化结果和 Open-Meteo adapter
  llm/
    contracts.py            LLM 消息/请求/响应，消费应用自己的 tool DTO
    openai_compatible_provider.py
                            OpenAI-compatible tools 编解码与错误归一化
```

首次调用携带工具定义，模型只能返回直接文本或一个应用 `ToolCall`。Orchestrator 从 Registry 获取白名单工具，工具重新验证参数并执行；第二次调用携带 assistant tool call 与 `ToolResult`，且不再提供工具，只允许生成最终文本。两次模型调用和工具执行共享同一个 Conversation lease 与总 deadline；lease 必须长于总 deadline。

A9.1 先接入 `POST /api/conversations/{id}/messages` 的非流式路径。工具调用状态 SSE 事件、并行工具、未知工具/非法参数故障矩阵和工具结果 Prompt Injection 分别由后续步骤处理，避免单步同时扩大传输协议、错误系统与安全面。

目录按实际能力增长，不提前建立空层：

- 当前保留现有 `core/db`、`alembic`、`chat`、`conversations` 和测试布局；它们不是 A9.1 的改动范围。
- 暂不增加 Repository；现有 Service 的查询没有跨用例复用证据。
- `agent/context/`、`summarizer.py`、`prompts/` 等在 A10/A12 出现真实预算、prompt 复用或压缩需求时再提取。
- `agent/tools/executor.py` 在需要统一鉴权、trace、取消或 error envelope 时再加入；当前 Registry 与 Tool 接口足够。
- `llm/providers/` 在出现真正不同的适配器时再拆；DeepSeek、GLM 与 Gemini 当前共用 OpenAI-compatible adapter。
- 新测试先放 `tests/agent/`；已有扁平测试不需要为目录美观整体迁移。

### 8.2 A10 受控 Agent Loop

A10 把 A9.1 的固定单工具流程升级为通用但有界的循环，同时保持 Provider、Tool 和 Conversation 三层职责不变：

```text
Conversation Service
  ownership / lease / context / final Message persistence
        ↓
Agent Orchestrator
  LLM decision → allowlist/tool → ToolResult → LLM decision → terminal state
        ↓
LlmProvider                         ToolRegistry
  provider-neutral LLM DTO            validated tool execution
```

循环控制规则：

- `max_steps` 定义为一次 AgentRun 最多允许的 LLM 决策次数。直接回答消耗 1 步；每次工具提议也消耗 1 步。
- 每一步都只接受至多一个应用 `ToolCall`，并从 Registry 重新确认工具白名单；模型不能凭工具结果文本扩大权限。
- 在最后一次允许的决策中，如果模型仍提议工具，服务端先校验工具名，但不执行该工具，以 `max_steps_reached` 终止。这样可以避免没有后续回答预算时执行未来可能带副作用的工具。
- 工具执行成功后，按顺序把匹配的 assistant ToolCall 与 tool ToolResult 加入下一轮请求；可恢复的领域错误以 `ToolResult(status="error")` 交给模型，技术型 Tool/Provider 失败保持原有错误边界。
- 整个循环共享一个 Run deadline；用户取消必须停止循环并沿 Provider/Tool 调用链传播，不能留下永久 running 状态。
- `completed`、`failed`、`cancelled`、`max_steps_reached` 是运行终态，不是 HTTP 状态。Conversation 只在获得完整最终回答后原子保存本轮 Message。

A10 按以下顺序演进：

- A10.1 受控循环与终止状态。
- A10.2 deadline、usage 与成本预算。
- A10.3 AgentRun/ToolCall trace。
- A10.4 MCP 最小闭环：本地 MCP Server、Client 边界和单个只读工具。
- A10.5 多工具与多 ToolCall：原生工具与 MCP 工具混合路由，安全并行和确定性结果顺序。
- A10.6 远程 MCP：Streamable HTTP、认证、超时、恢复、资源上限和生命周期。
- A10.7 工具事件 SSE：内部 Agent 事件与前端工具状态。
- A10.8 固定 eval：在工具来源和协议稳定后补齐跨场景回归集。

完成 A10.3 时，每一步仍只接受一个 `ToolCall`；A10.5 明确扩大该契约。工具事件 SSE 不在前置切片中伪装成已完成能力，A10.8 eval 也必须与单元/契约测试区分：每一步仍必须测试成功和失败路径，后移的只是跨场景回归套件。

### 8.3 A10.2 Usage 与 Run 预算

非流式 LLM 调用在 Provider 边界把供应商 usage 归一化为应用自己的 input/output token。单次调用 timeout、单次 Tool timeout 和整个 AgentRun deadline 保持分层，不能用一个“超时”字段混掉。

Run token 预算遵循以下顺序：

```text
Provider 返回 response + usage
→ 累计本轮 input/output token
→ 检查 Run 总预算
→ 未超限才允许执行该响应提议的工具或返回最终回答
```

因此一次响应最多会让总量超出预算一个由 `max_tokens` 限定的有界额度；这比维护一个与真实供应商不一致的本地 tokenizer 更诚实。超限后不再调用 Provider，也不执行当前响应提议的工具。Token、耗时、成本和最终失败原因是运行观测数据，A10.2 先在 Orchestrator 结果/异常中暴露，A10.3 再持久化。

### 8.4 A10.3 AgentRun Trace 与查询边界

非流式消息成功响应除 assistant message 外返回 `run_id`。`GET /api/runs/{runId}` 是登录用户可调用的只读诊断接口，必须同时校验 AgentRun 所属 Conversation 的 owner；不存在与非 owner 统一返回 404。

返回内容仅包含 Run 白名单元数据和已执行 ToolCall 摘要：状态、provider/model、时间/耗时、steps、token、成本、稳定失败码及工具名/状态/错误码。不得返回 Prompt、Message 正文、工具参数/结果正文、Session token 或 Conversation lease。

PostgreSQL 保存运行生命周期和工具摘要；结构化日志用同一 `runId` 关联过程事件。A10.3 先覆盖非流式 Agent 路径，SSE `runId` 仍只是传输关联 ID，工具事件 SSE 后续单独实现。

### 8.5 A10.4 MCP 最小闭环

A10.4 训练 MCP Host、Client、Server 分层，以及 MCP 与 LLM Function Calling 的边界。模型仍然只产生应用自己的 `ToolCall`；后端 Registry、Orchestrator、权限、预算和 trace 不依赖 MCP SDK。MCP 只负责工具发现和跨进程/跨服务调用，不替代模型工具调用协议。

```text
LLM
  → application ToolCall
  → ToolRegistry allowlist
  → McpToolAdapter
  → MCP ClientSession
  → local stdio MCP Server
  → normalized ToolResult
```

首切片只接入一个本地只读工具 `search_places`：

- MCP Server 使用确定性 fixture，避免把网络、API Key 和第三方服务稳定性混进协议学习。
- 后端作为 MCP Host/Client，在应用 lifespan 中建立和关闭连接；不能每个请求创建 Session 或子进程。
- MCP SDK 类型只存在于 gateway/adapter 内，注册进 Registry 的仍是应用 `Tool`。
- 外部工具名映射为稳定的应用名 `mcp_<server>_<tool>`；原始名只由 adapter 在调用时使用，名称冲突在启动时 fail closed。
- 只注册配置中的 allowlist。模型和用户都不能选择 Server URL、启动任意命令或扩大工具集。
- MCP 工具描述、JSON Schema 和返回内容都是不可信输入。Host 校验参数对象 Schema，限制描述/结果大小，并只接受可归一化结果。
- 首切片优先读取 MCP `structuredContent` 并映射到现有 `ToolResult.data`；不支持的 content 格式作为 `mcp_invalid_result` 失败，不做宽松文本猜测。
- MCP 连接失败、调用超时、协议错误、进程退出和非法结果映射到稳定的工具/Provider 错误边界。取消必须关闭待处理调用并传播到 Orchestrator。
- Trace 只记录规范化工具名、状态、耗时和错误码，不记录工具参数、结果正文、认证头或完整 MCP 消息。
- 首切片不支持 MCP `resources`、`prompts`、sampling、elicitation、OAuth 或由模型动态发现新 Server。

客户端文件边界固定在 `app/agent/tools/mcp/`：

- `client.py` 定义应用侧 `McpClient` 接口、归一化描述符和调用结果，并包装 SDK `Client`；SDK 类型不能越过此文件。
- `manager.py` 负责应用生命周期、连接配置、工具发现、allowlist、应用工具名映射和资源关闭。
- `adapter.py` 为每个允许的 MCP 工具实现现有 `Tool`，负责参数预检、原始结果归一化和稳定错误映射。

A10.4 的 `travel_places` 确定性 Server 已退出产品配置；协议测试 fixture 只保留在 `backend/tests/fixtures/`。A10.7.5 起产品内置 Server 使用本地高德 MCP（stdio），仍不能移入 FastAPI 的 `app/` 包。Node 运行依赖由 `backend/mcp-runtime/npm/package.json` 与 lockfile 锁定；本地和容器都通过 `npm ci` 安装，`builtin.yaml` 只引用相对运行时入口，不在启动时解析或下载包版本。

可运行 happy path：登录用户询问地点推荐，fake Provider 提议 `mcp_travel_places_search_places`；adapter 调用本地 Server，返回结构化地点、来源和观测时间，第二次 LLM 基于 `ToolResult` 完成回答。

可运行 failure path：工具不在 allowlist 时不连接 Server；Server 退出、调用超时或返回非结构化内容时 Run 稳定失败，Conversation lease 释放且不保存半轮 exchange。

可观察证据：真实本地 stdio 子进程契约测试证明发现和调用成功；fake transport 测试证明超时、断连、非法 Schema、非法结果与取消；AgentRun trace 可见规范化工具名、终态和耗时，但不含参数或结果正文。

明确不做：多 ToolCall、并行执行、远程 HTTP MCP、工具事件 SSE 和固定 eval 回归集；这些分别由 A10.5—A10.8 实现。

### 8.6 A10.5—A10.8 演进边界

- A10.5 把 `LlmResponse` 从单 `tool_call` 扩展为有序 `tool_calls`，并同步修改 assistant tool-call 消息契约。所有调用先做 allowlist、call ID 唯一性、数量和参数预检；只有 Host 标记为并行安全的只读工具才并行执行。结果按调用顺序稳定返回。可恢复领域错误交给模型；技术型失败取消同批未完成调用并终止 Run。写工具以后默认串行并要求用户确认。
- A10.6 在 adapter 下增加 Streamable HTTP transport，认证信息和 Server 地址只来自后端配置。连接恢复不能自动重放结果未知的工具调用；对只读调用和对有副作用调用使用不同 retry policy。所有连接、请求和结果都有上限并在 lifespan 关闭。
- A10.7 定义应用自己的 Agent 事件，再由 SSE route 转为 `tool.started`、`tool.completed` 等传输事件；前端不解析 MCP 或供应商原始事件。Stop 必须同时停止传输订阅、待执行工具和上游模型调用。
- A10.8 用 fake Provider、native/MCP fake tools 和可控 clock 建立跨场景 eval，覆盖正常混合工具、并行、注入、非法批量、技术失败、取消、MCP 断连和上限。真实 MCP/Provider smoke 单独手动运行。

### 8.7 A10.6—A10.12 多 MCP、凭证与授权演进

多 MCP 不是一次性建设完整 OAuth 平台。先证明系统管理的静态多 Server 配置安全、可回滚和可评测，再引入用户级凭证、OAuth、Run 暂停恢复和用户自定义 Server。每一阶段都必须有独立可运行证据，不能用后一阶段的功能替代前一阶段的验收。

- A10.6.2a：后端配置支持多个静态 MCP Server；每个 Server 独立拥有 URL、认证信息、allowlist、超时和并行安全白名单。`server_id` 全局唯一，工具公开名继续使用 `mcp_<server>_<tool>`。配置层增加全局 Server 数和工具总数上限，避免多个 Server 共同挤占 Agent 上下文。
- A10.6.2b：系统级 token 只来自后端环境或密钥管理边界；为每个 Server 独立注入认证头，禁止重定向、认证头泄漏和不安全 HTTP URL。任一 Server 启动失败时关闭此前连接，不注册部分工具；启动顺序保持确定，关闭顺序保持 LIFO。
- A10.6.3：增加内置 Server 配置加载器。YAML 只保存 Server、Transport、认证模式和环境变量名称，不保存真实 token；YAML 与未来数据库配置最终都归一化为同一个内部配置模型，Manager 不感知配置来源。第一版静态配置可先使用环境变量，YAML 不是安全认证的前置条件。
- A10.7：工具事件 SSE 是 Consent 交互的基础。先定义应用自己的 `tool.started`、`tool.completed`、`tool.failed` 等内部事件，再由 SSE 传输层编码；前端不解析 MCP SDK 或 Provider 原始事件。
- A10.7.5：优先接入本地高德 MCP，作为系统管理的静态 stdio Server。YAML 保存受控 runner 和工具 allowlist，`AMAP_MAPS_API_KEY` 只从后端 env 注入；stdio 子进程只能接收显式声明的 env 白名单。高德当前以 text content 返回 JSON，必须按具体 Tool 使用 `text_json_tools` 白名单做有界、仅 object 的归一化，不能按 Server 全局放宽或猜测任意文本。首批仅开放地理编码、POI/地点搜索和路线规划等只读工具，默认串行。A10.9—A10.12 暂停。
- A10.8：先固定静态多 MCP 的 Eval 场景，包括两个 Server 正常、同名工具映射、重复 server ID、单 Server 失败回滚、认证失败、重定向、token 泄漏、工具总数上限和取消。
- A10.9：引入 `McpCredentialProvider`，按服务端认证上下文中的 `user_id + server_id` 解析用户凭证。用户 token 不能作为工具参数，不能由模型提供，也不能在全局固定-header 连接中缓存。第一版用 fake/in-memory credential store 验证两个用户交错调用时不串用；用户隔离优先于连接池优化。
- A10.10：接入 MCP OAuth 连接、Callback、state + PKCE、Access Token / Refresh Token 交换与刷新。Token 必须使用成熟加密方案存储，密钥不进入 DB；刷新需要并发保护，授权撤销和过期要有明确行为。建议先用本地 fake OAuth Server，避免第三方网络把协议和安全边界混在一起。
- A10.11：实现 `WAITING_FOR_AUTHORIZATION`、可恢复 checkpoint、授权事件、`POST /api/runs/{runId}/resume` 和 owner/state 校验。暂停时必须释放 Conversation lease；恢复时重新获取 lease 与 fencing token。checkpoint 只保存恢复所需的最小 pending ToolCall 和上下文，不能保存 Cookie、token 或完整聊天历史；未知执行结果不能自动重放。
- A10.12：用户自定义 MCP 必须限制为远程 Streamable HTTP，禁止任意 stdio command、loopback/私网/云元数据地址、DNS rebinding 和跨安全边界重定向，并施加请求大小、超时、工具数量与每用户配额。删除 Server 时同步撤销凭证。
- A10.13：不再等待 A10.11，也不再只是可选对照实验。2026-12-04 起由 Phase 4L 的 LangGraph Travel Planner V1 主线取代；旧 Agent 仅作短期回退，不继续扩展新的 Planner 能力，V1 切换后删除。

跨阶段不变量：

- 模型只产生应用 `ToolCall`，不选择 MCP URL、认证头或 Server；Registry、Adapter 和 Host 策略负责路由与授权。
- MCP Access Token 是 Travel 后端到远程 MCP 服务的凭证，不是最终用户资源权限，也不是下游第三方 API token。用户资源授权仍由后端 owner/member 条件执行。
- 系统级静态 Server 可以使用应用级连接；用户专属 Server 必须使用按 `user_id + server_id` 隔离的连接作用域或短生命周期连接，不能共享固定认证头。
- OAuth Consent Event、工具审批和 MCP 令牌失效是不同状态；它们不得共用同一个含糊的“需要确认”响应。

### 8.8 LangGraph Travel Planner V1 主线

从 2026-12-04 起，项目直接建设 LangGraph Travel Planner Agent V1，不再把长期维护两套 Agent Runtime 作为目标。这里的“直接建设 V1”不等于一次性删除现有 Agent：旧 Loop 在 V1 可运行前暂时承载现有 Chat，但停止新增能力，并在 V1 接入、验收和切换后删除。

心智模型：

```text
HTTP 消息
  → Conversation 历史与可信运行上下文
  → Graph State 初始化
  → Node 转换 State
  → 条件边决定下一步
  → 最终业务结果
  → Message / AgentRun 持久化
  → JSON 或 SSE 返回
```

三个边界始终不变：

- Graph State 只保存一次执行中的业务数据，例如需求草稿、可信需求、计划、校验问题和尝试次数。
- Runtime Context 保存执行依赖，例如 Provider、Conversation 历史、可信当前时间、默认配置和 Trace；它不进入可持久化 State。
- Conversation Service 负责认证、ownership、lease、事务和最终持久化；Node 不直接操作数据库。

Graph 要逐步长大，而不是先写一个依赖固定城市或固定返回结果的演示。每一个增量都必须对应真实业务数据流的一步，并且可以独立测试。

过渡规则：

- V1 的开发入口是顶层 `app/planner/`，与旧 `app/agent/` 物理隔离，不再建设通用双 Runtime 抽象。
- V1 在 `G1` 到 `G4` 使用真实 Graph 测试入口，不接管现有 Chat。
- `G5` 建立完整 `/api/v1` Conversation JSON API，`G6` 增加 SSE。
- 切换完成后删除旧 `orchestrator.py`、旧专用测试和临时开关，不保留永久 Legacy 分支。
- Provider、Tool Registry、MCP、AgentRun Trace、Conversation Service 和 SSE 是共享基础设施，不随旧 Agent 删除。
- `app/planner/` 不得导入 `app.agent.orchestrator` 或复制旧 Agent Loop；需要复用基础设施时，只依赖 Registry、Context、Trace 和事件等明确接口。

目标能力：

- 用户用自然语言描述旅行需求，Agent 将其提取为结构化 `TravelRequest`。
- 必要信息缺失时返回澄清问题并结束本次执行。
- 通过现有 Tool Registry / MCP 查询景点、天气、餐饮和交通参考信息。
- 生成结构化多日行程，并记录资料来源、估算和待确认事项。
- 预算、必去景点覆盖、天数、规划次数等确定性规则由 Python 校验，不由模型口算。
- 校验失败时通过条件边有限次重规划；达到上限后返回可解释的降级结果。
- 每个阶段都记录 V1 的可运行证据；不要求为了对照而维护已退出主线的旧实现。

V1 的通用默认值来自后端配置，不伪装成用户明确输入，也不在业务代码中固定目的地、景点或价格：

```text
目的地：必须由用户提供或从对话中提取；缺失时澄清
出行天数：配置默认值，缺失时记录 assumption
出行人数：配置默认值，缺失时记录 assumption
旅行风格：配置默认值，缺失时记录 assumption
出发城市、预算、日期：缺失时保持未知，不虚构确定信息
必去景点、兴趣：只来自用户表达，不注入固定景点
```

没有真实查询依据时，不得把价格、天气、开放时间或可用性描述成实时信息；必须标明估算、来源和待确认项。

#### 8.8.1 目标架构与职责边界

```text
FastAPI Route
  HTTP 输入、认证入口、SSE 传输
          ↓
Conversation Service
  ownership、Conversation lease/fencing、上下文读取、最终 Message 持久化
          ↓
Agent V1（LangGraph）
  StateGraph + Node + Edge + conditional routing
  └─ Planner Nodes
       ├─ analyze / clarify
       ├─ research
       ├─ generate itinerary
       ├─ deterministic validation
       └─ finalize
          ↓
现有基础设施
  LlmProvider、ToolRegistry、MCP Client/Adapter、AgentRuntimeContext、
  AgentRunTrace、PostgreSQL、应用 Agent 事件与 SSE 编码
```

过渡期间，Conversation Service 可以先继续调用旧 Agent；G5/G6 完成 `/api/v1` 验收后切换为 Agent V1。过渡状态不是长期目标。

#### 8.8.0 手写学习与框架替换原则

项目采用 bottom-up 学习路径，但手写实现不是永久架构：

- 手写 Agent Loop、ToolCall 配对、预算、取消和 Trace 的目的，是先理解 Agent 的状态转换、失败边界和信任边界。
- 心智模型建立并通过测试后，通用能力应逐步替换为 LangGraph、LangChain 或其生态实现，避免重复维护 Provider、middleware、callback、retriever、checkpoint 等轮子。
- 每个替换必须先作为隔离 spike 验证，再小步接入主链路；不得一次性推倒并重写整个 Planner。
- 替换的验收同时要求原有 deterministic tests、Eval、取消、timeout、usage、授权和资源关闭行为不退化。
- 首个优先候选是独立 `app/llm_langchain/` adapter，直接建立在 LangChain `BaseChatModel` 上，不要求兼容旧 `app/llm/` 的请求、响应或 Provider 类型；按“基础文本 `ainvoke` 与 DeepSeek → ToolCall/结构化输出 → `astream`/取消 → 多 Provider/超时/重试/预算/降级”四阶段扩展。验证通过后再决定主链路迁移方式，旧主链路在 adapter 阶段保持可运行。
- Conversation ownership、lease/fencing、Message/AgentRun 事务、Tool/MCP allowlist、凭证隔离、业务审计 Trace、应用 SSE 协议和业务 Eval 始终由应用拥有，不交给框架。
- 不继续扩展即将由成熟框架替代的通用运行时；只有业务规则、安全策略和应用协议继续在仓库内演进。

边界规则：

- `TravelState` 只保存一次规划任务的工作数据，不等于数据库中的 `Conversation` 或 `Message`。
- PostgreSQL 继续保存 Conversation、Message、AgentRun 和 ToolCall；LangGraph Checkpointer 只保存恢复执行所需的 Graph 状态，不能替代业务消息持久化。
- `thread_id` 只关联 Graph 执行，不是鉴权凭证；每次调用和恢复仍由 Conversation Service 校验当前用户与资源所有权。
- Provider 客户端、数据库 `AsyncSession`、httpx 客户端和 MCP Session 不进入可持久化 State；通过 Runtime Context 或依赖注入提供，恢复时重新获取。
- Provider 等不可序列化依赖不进入可序列化 Context Schema；Graph 使用 `StateGraph[TravelState, PlannerContext]` 显式声明 Context 泛型，运行时通过 `ainvoke(context=...)` 注入。Context dataclass 构造时校验 Provider 接口、时间、时区和历史边界。
- LangGraph Node 复用应用自己的 `Tool` / `ToolRegistry`，不能让业务节点直接依赖高德、MCP SDK 或任一模型 SDK。
- 模型负责理解、生成和判断；预算求和、字段校验、必去景点覆盖和重规划次数必须保留为纯 Python 规则。
- 前端只消费应用自己的 API 与 SSE 事件，不感知 LangGraph、LangChain、MCP 或模型供应商内部类型。

建议模块边界：

```text
backend/app/agent/
  orchestrator.py             旧 Agent，仅过渡期回退，切换后删除
  context.py                  可信的请求级运行上下文
  events.py                   应用内部 Agent 事件
  trace.py                    Run 观测收集器
  tools/                      现有 Tool、Registry 和 MCP Adapter

backend/app/planner/
  state.py                    TravelState 与字段职责
  context.py                  Graph 运行依赖与可信上下文
  config.py                   Planner 本地默认配置与不可变配置快照
  models.py                   TravelRequest、TravelPlan、预算与校验模型
  structured.py               结构化 ToolCall Schema 与解析
  graph.py                    StateGraph 组装与条件边
  nodes.py                    V1 节点；数量增长后再拆目录
  validation.py               必去景点、天数、预算等确定性规则
  events.py                   V1 阶段业务事件
  presenter.py                结构化计划 → 持久化 Markdown / API DTO
  service.py                  Conversation 生命周期与 Graph 编排
  router.py                   /api/v1/conversations 路由
  studio.py                   仅开发用 Provider/Context 装配入口

backend/langgraph.json        LangGraph CLI 与 Studio 配置
```

`planner/models.py`、`structured.py` 和 `validation.py` 是 LangGraph 无关的领域/模型边界；Graph 节点调用它们。`planner` 不复制旧 Agent Loop，也不要为了未来换框架提前创建抽象层。

#### 8.8.2 基础设施复用清单

| 能力 | 当前边界 | LangGraph V1 用法 |
| --- | --- | --- |
| 身份与资源所有权 | FastAPI dependency、Conversation Service owner-scoped 查询 | 原样复用；Graph 不直接鉴权 |
| Conversation 并发 | `processing_token` lease 与 fencing | 原样复用；暂停时必须释放，恢复时重新获取 |
| LLM 调用 | `LlmProvider` 与应用自己的请求/响应 DTO | 在 Node 中通过 Provider 接口调用；不泄漏供应商原始事件 |
| Tool / MCP | `Tool`、`ToolRegistry`、`McpToolManager`、`McpToolAdapter` | Node 调用 Registry；MCP Client/Adapter 与配置不变 |
| Run Trace | AgentRun / ToolCall 与 `AgentRunTrace` | 贯穿 Graph 执行；增加 node/step 语义但保持白名单元数据 |
| SSE | 应用 Agent 事件 → conversation route 编码 | 增加阶段进度事件；不把 LangGraph stream 原样发给前端 |
| 消息持久化 | Conversation Service 原子保存完整 exchange | Graph 成功返回最终回答后仍由 Service 提交 |
| 前端 | 只消费应用 SSE/REST | G6 前保持不变；后续只消费统一业务事件 |

#### 8.8.3 Graph 增量演进与 State

V1 采用 Workflow + Agent 混合结构，不先引入 Multi-Agent（多 Agent 协作）。Graph 按下面顺序长出来，每一步都是真实能力，不使用固定城市、固定行程或预填 destination 冒充功能。

G1：需求提取

```text
START → analyze_requirements → END
```

`analyze_requirements` 真实调用 Provider，通过 native structured output 得到 `TravelRequestDraft`。本步只增加 `user_message` 和 `request_draft`，不接工具、不接 API。`langgraph.json` 同时暴露生产拓扑 `travel_planner` 和开发执行入口 `travel_planner_studio`；后者只创建真实 Provider 与 Context 并调用同一个编译 Graph，不复制业务 Node/Edge 拓扑。

G2：确定性需求门禁

```text
START → analyze_requirements → validate_requirements → END
```

`validate_requirements` 应用 Planner 本地配置默认值、记录 assumptions、识别缺失/非法信息，生成可信 `TravelRequest` 或澄清结果。State 增加一个 `requirements: RequirementGateResult`，由它统一承载 `request`、`assumptions`、`warnings`、`issues`、`clarification_question` 和门禁 `status`，避免 Graph State 与校验函数重复维护同一字段组。Planner 默认值通过 `PlannerContext` 注入，不进入 State，也不由 Node 直接读取全局配置。用户未明确币种时使用 `PlannerSettings.default_currency`（默认 CNY）并记录 assumption；常见中英文币种名称规范化为 ISO 三字母代码，未知币种要求澄清。显式 start/end 日期会推导并校验出行天数，不能与用户明确天数冲突。

G3：逐日行程生成与确定性组装

```text
START
  ↓
analyze_requirements
  ↓
validate_requirements
  ├─ 需要澄清 → finalize → END
  └─ 需求可信 → plan_day ←──────────┐
                    ↓               │
               validate_day         │
                    ├─ 通过 → advance_day
                    └─ 可修复 ───────┘
                          ↓
                  assemble_itinerary → END
```

`plan_day` 每次只调用 Provider 生成当前一天，通过 native structured output 得到活动、当天费用估算和规划说明。模型不返回 `day_number`、日期、计划标题、总币种或总费用；这些信息由 Python 在组装阶段产生。State 增加 `current_day_number`、`current_day_plan`、`day_plans`、`day_planning_attempts` 和 `total_planning_attempts`。

单日请求包含可信 `TravelRequest`、当前天数、剩余天数、尚未覆盖的必去景点、已经通过的日期摘要，以及上一次单日校验问题。这样既限制单次输出规模，又避免每天完全孤立生成。`validate_day` 只校验当前天的活动密度；`advance_day` 仅在通过后追加或替换该天，前序已通过内容不会因后一天失败而被清空。

G4：确定性计划校验与有限修复

```text
START
  ↓
analyze_requirements
  ↓
validate_requirements
  ├─ 需要澄清 → finalize → END
  └─ 需求可信 → plan_day ↔ validate_day / advance_day
                                      ↓
                              assemble_itinerary
                                      ↓
                                validate_plan
                                  ├─ 通过 → finalize → END
                                  ├─ 全局问题且尚未超限
                                  │       → prepare_plan_repair
                                  │       → 只重规划目标一天
                                  └─ 达到上限 → finalize_with_warnings → END
```

Python 校验每日活动密度、最终天数、必去景点覆盖、费用分项求和、币种和预算上限。每一天总尝试上限默认是两次（首次生成加一次修复）；全部日期齐备后，全局预算或必去景点问题默认最多再触发一次定向修复，并优先选择最昂贵或最适合补足覆盖的一天。每次定向修复只替换目标日期，不重新生成全部计划。更少的默认尝试次数用于限制失败路径的连续模型调用和 wall-clock 长尾。

State 增加 `current_day_issues`、`repair_mode`、`plan_repair_attempts`、`plan`、`plan_issues` 和 `final_message`。单日达到尝试上限仍不合格时返回包含已完成日期和失败原因的降级结果；全局问题达到修复上限时返回最后组装计划、费用总额和未解决 issue。

Provider 请求新增任务级 `max_output_tokens`。需求分析、单日规划分别使用独立预算，Provider 实例上的 token 数是硬上限，不是所有任务共用的任务预算。创建 `PlannerContext` 和加载 Studio Graph 时必须先校验所有任务预算不超过当前 Provider 输出上限，配置矛盾应在发出模型请求前失败。上游 `finish_reason=length` 必须映射为明确的输出截断错误并保留已发生的 usage；该错误以及单日结构化输出错误都进入当天有限重试，不得把半截 JSON 当作普通非法 ToolCall，也不得自动补全缺失数据。需求分析阶段仍 fail closed。

每日 planning notes 合并后仍受最终模型约束。上限按最大当天数乘每日允许 notes 数，再为默认币种说明保留一个位置，避免所有逐日调用完成后才在组装阶段触发 Pydantic 上限错误。

G7 的目标行程流程（在已有基础行程上插入 Research）：

```text
START
  ↓
analyze_requirements
  ↓
validate_requirements
  ├─ 信息缺失 → finalize_clarification → END
  └─ 信息完整 → research
                  ↓
                plan_day
                  ↓
             assemble_itinerary
                  ↓
              validate_plan
                  ├─ 通过 → finalize → END
                  ├─ 未通过且修复次数未超限 → targeted plan_day repair
                  └─ 达到上限 → finalize_with_warnings → END
```

State 按数据流增量增长，不提前塞入未来字段：

| 阶段 | State 新增字段 | 数据流位置 |
| --- | --- | --- |
| G1 | `user_message`, `request_draft` | 原始输入 → 结构化理解 |
| G2 | `requirements: RequirementGateResult` | 理解 → 可信需求或澄清结果 |
| G3 | `current_day_number`, `current_day_plan`, `day_plans`, `day_planning_attempts`, `total_planning_attempts` | 可信需求 → 逐日候选 → Python 组装 |
| G4 | `current_day_issues`, `repair_mode`, `plan_repair_attempts`, `plan`, `plan_issues`, `final_message` | 单日与全局校验 → 定向修复或降级输出 |
| G5—G6 | 不增加 Graph State | Graph 输出 → 业务持久化与传输 |
| G7 | `research` | 需求 → 外部事实 → 规划 |

状态设计原则：

- 复杂业务对象使用 Pydantic 模型校验，State 使用 `TypedDict` 表达字段结构。
- 用户明确输入、代码默认值和 Agent 假设必须分开；默认值写入 `assumptions`，未知信息不得伪装成事实。
- 字段由单一节点负责时直接覆盖，不滥用 `Annotated` / Reducer。
- 只有确实存在并行节点合并同一字段时再引入 Reducer；不为了使用 `MessagesState` 把对话历史复制进 Planner State。
- `recursion_limit` 只是框架安全阀；单日尝试次数与全局定向修复次数分别由 `day_planning_attempts`、`plan_repair_attempts` 和配置显式限制。

#### 8.8.3.1 运行时配置来源

LLM 运行配置必须只有一个明确来源，不能把 IDE、旧 shell、根目录 `.env` 和 `backend/.env` 隐式混合。配置来源由进程级 `CONFIG_SOURCE` 显式选择，不能和业务环境 `APP_ENV` 混为一谈，因为部署的 dev 环境同样可能使用 `APP_ENV=development`。

- `CONFIG_SOURCE=dotenv`：只读取 `backend/.env`，忽略同名进程环境变量，避免旧终端值覆盖本地文件。本地直接运行 `uv run` 时若未设置，默认使用该来源。
- `CONFIG_SOURCE=environment`：只读取进程环境，由 Compose、Secret Manager 或平台注入；容器不在内部读取 `.env` 文件。
- 未显式设置时，`APP_ENV=test` 或 `production` 兼容回退到进程环境；其他本地开发场景回退到 dotenv。
- 显式构造参数仍可覆盖来源，供单元测试和组合根注入使用。

API 和 LangGraph Studio 使用同一个 `ResolvedLlmConfig` 解析函数。API 在 lifespan 启动时、Studio 在 Graph 模块加载时输出脱敏启动日志，至少包含服务名、Provider、model、单次输出上限、配置来源和 `.env` 路径，并单独记录 `api_key_configured`。日志不得包含 API Key 或完整 `.env` 内容。这样每个 API/Studio 进程都能直接证明自己实际使用哪套配置。

#### 8.8.3.2 Responses、Strict Function Calling 与 Structured Output

Provider 使用两条明确协议路径，不能把二者混成同一种结果：

- Responses Provider：DeepSeek、GLM、OpenAI 使用应用自有 Item 输入、`store=false` 和 run-local reasoning continuation；GLM base URL 为 `https://open.bigmodel.cn/api/v1`。
- Chat Completions Provider：Gemini 继续使用 messages + function calling。

工具与结构化结果分别遵循：

- MCP 和可执行工具进入 `ToolDefinition`，模型仍返回应用 `ToolCall`；后端 Registry、allowlist、Schema 复验、执行、Trace 和取消逻辑不变。
- Planner 的需求提取与逐日规划使用 `LlmStructuredOutputSpec`：Responses 映射为 `text.format.json_schema`，Chat Completions 映射为 `json_object` + 应用生成的 Schema 指令，最终都返回 `LlmStructuredOutputResult`。
- 所有模型节点共享 `planner_node_profile()`：prompt、temperature 和 `max_output_tokens` 集中定义；`PlannerSettings.output_token_limit(node)` 是 token 分配的唯一入口。
- Pydantic 普通 JSON Schema 在发送前由 `structured_schema.py` 转成 strict-compatible Schema：对象字段全部 required、`additionalProperties=false`、移除 `default`。
- strict 是生成约束，不是信任边界。模型参数和结构化 JSON 进入业务层前仍必须经过 Pydantic 校验。
- Chat Completions 的 `json_object` 只保证 JSON 语法，不保证满足 Schema；返回值仍必须经过 Pydantic 校验，非法结构进入 `StructuredOutputError`。

Responses 流只向应用层暴露文本增量和完整终态。reasoning、工具参数原始 delta 和供应商 SSE 类型不得进入前端协议；结构化输出模式下也不得把半截 JSON 当作 `text.delta` 推给客户端。

#### 8.8.4 V1 接入与旧 Agent 删除规则

- `G1` 到 `G4` 使用 `graph.ainvoke()`、`astream()` 和 fake 依赖验证 Graph，不接管现有 Chat。
- `G5` 建立完整 `/api/v1/conversations` JSON API，接入 Conversation ownership、lease、Message 持久化和 AgentRun Trace。发送消息时先用最小结构化输出判定最新消息是否属于旅行规划；非规划消息保存为完成 exchange，`plan=null`，但不调用 Planner Graph。
- `G6` 增加 `/api/v1/conversations/{id}/messages/stream`；前端只消费应用阶段事件，不解析 LangGraph 内部事件。
- 集成期间只保留一个最小、临时的代码切换点；不建设 `PlannerRuntime` 协议、工厂、Legacy adapter 或永久双 Runtime 测试矩阵。
- V1 至少完成一次真实旅行规划，并覆盖成功、澄清、工具失败、预算超限、取消和 Conversation 隔离后，才允许切换默认 Agent。
- 切换后删除旧 `orchestrator.py`、旧专用测试和临时切换点；共享 Provider、Tool/MCP、Trace、数据库和 SSE 不动。
- 旧 Agent 在切换前只做维持现有行为的必要修复，不新增 Planner 能力。
- 每个 V1 阶段在 `PROGRESS.md` 记录训练能力、运行命令和可观察证据，不以“代码已写”代替验收。

#### 8.8.5 阶段、验收与证据

| 阶段 | 目标 | 可运行验收 | 可观察证据 |
| --- | --- | --- | --- |
| G1 需求提取 Graph | 真实 LLM 结构化需求分析、Context 与最小 State | `START → analyze_requirements → END` 可运行；任意城市不依赖白名单 | structured output、draft、Provider usage、Studio 图 |
| G2 需求门禁 | 默认值、假设、澄清、确定性请求校验 | 合法需求产出 `TravelRequest`；缺失目的地不进入后续 | assumptions、issues、clarification、节点分支 |
| G3 逐日规划 | 真实 LLM 每次生成一个结构合法的 DayPlan，Python 负责组装 | 需求可信后按天循环生成；第 N 天只使用已通过的前序上下文 | native structured output、逐日 usage、单日模型调用预算 |
| G4 计划校验与修复 | Python 校验单日和最终计划，条件边执行局部与全局有限修复 | 单日失败只重试当天；全局预算/覆盖失败只替换目标日；超限后 warnings 终止 | 校验 code、逐日 attempts、plan repair attempts、预算总和、终止证据 |
| G5 V1 JSON API | 完整 `/api/v1/conversations` 路由与持久化 | 列表、创建、历史、发送消息均可用；成功/澄清/失败事务正确 | HTTP 契约、Message/AgentRun、lease 测试 |
| G6 V1 SSE | 阶段事件、取消和断连清理 | `/messages/stream` 可观察分析、规划、修复进度 | 事件序列、取消终态、无半轮 Message |
| G7 Research | Graph 内复用 Tool Registry / MCP | 独立查询并行聚合，部分失败不伪装成事实 | ToolCall 轨迹、source、observed_at、实时性标记 |
| G8 生产化与清退 | Trace、限额、eval、Checkpoint 基础、旧 Agent 删除 | 全量失败矩阵通过；旧路径删除后共享设施回归通过 | run/tool/node 轨迹、成本/延迟、eval 报告、删除 diff |

阶段顺序固定为 G1 → G8。G9 及之后的 RAG、Subgraph、Human-in-the-loop、Multi-Agent、A2A、长期记忆等能力在 V1 稳定后按真实业务需求引入，不能提前扩大当前范围。

LangSmith 是评估候选，不是 V1 前置依赖；只有现有 `runId`、结构化日志和 eval 无法回答具体诊断问题时再接入，避免为了平台展示重复建设 Trace。

每个阶段结束都要回答：

1. 这个能力在 V1 中由哪个 State、Node 或确定性规则负责？
2. 哪些错误必须在 Node 内处理，哪些必须终止整个 Run？
3. 新增了哪些状态、调用和测试成本？
4. Provider、Tool Registry、MCP、DB、Trace 和 SSE 哪些被复用？
5. 当前是否仍需要旧 Agent？是否已经满足删除条件？

#### 8.8.6 V1 完成定义

业务交付：

- 能解析自然语言旅行需求，识别缺失信息并提出澄清问题。
- 能记录并展示默认假设、数据来源和风险提示。
- 能查询景点、天气、餐饮和交通参考信息。
- 能按请求中的天数和必去景点生成结构化行程；没有硬编码目的地或景点。
- 能计算包含往返交通的总预算，识别预算超限并有限次调整。

工程交付：

- Agent V1 成为唯一默认 Agent，复用现有 Provider、Tool/MCP、Trace 和业务持久化。
- 旧 Agent 在主链路切换并稳定后删除，不保留永久双 Runtime。
- State、Checkpoint 和业务数据库职责清晰。
- 节点、业务规则、完整 Graph 和失败路径都有测试。
- SSE 不暴露 LangGraph 内部细节，取消、异常和 Conversation 隔离正确。
- 每个阶段都有可运行证据，并能解释 V1 如何逐步替换旧路径。

## 9. 核心数据模型

```text
User
Session
Trip
TripMember
Conversation
Message
AgentRun
ToolCall
Memory
KnowledgeDocument
KnowledgeChunk
Attachment
ItineraryItem
```

关系：

```text
User 1—N Conversation
User 1—N Memory
Conversation N—0..1 Trip
Conversation 1—N Message
Message 1—N AgentRun
AgentRun 1—N ToolCall
KnowledgeDocument 1—N KnowledgeChunk
Trip 1—N TripMember N—1 User
Trip 1—N Attachment
Trip 1—N ItineraryItem
```

`Message` 保存最终稳定消息；`AgentRun` 保存一次生成的状态、耗时、模型和 token 用量；`ToolCall` 保存工具执行轨迹。不要把每个 token 写入数据库。

## 10. API 草案

### 10.1 鉴权

```text
POST /api/auth/register
POST /api/auth/login
POST /api/auth/logout
GET  /api/auth/me
```

### 10.2 Trip

```text
POST   /api/trips
GET    /api/trips
GET    /api/trips/{tripId}
PATCH  /api/trips/{tripId}
DELETE /api/trips/{tripId}
```

### 10.3 对话与 AI

```text
POST /api/conversations                A7 创建 Conversation，只返回 ConversationResource
GET  /api/conversations                A7 读取当前用户的 Conversation 列表
GET  /api/conversations/{id}/messages  A7 Cursor 分页读取历史
POST /api/conversations/{id}/messages  A7 发送首条或后续 content，返回 assistant 回复
POST /api/conversations/{id}/messages/stream  A8 同语义 SSE
GET  /api/runs/{runId}                 A10.3 owner-scoped AgentRun 诊断
GET  /api/trips/{tripId}/messages
POST /api/trips/{tripId}/runs/stream    SSE 流式生成
POST /api/runs/{runId}/cancel
```

Agent V1 使用完整版本化 Conversation API，旧 `/api` 在切换前保持兼容：

```text
GET  /api/v1/conversations
POST /api/v1/conversations
GET  /api/v1/conversations/{id}/messages
POST /api/v1/conversations/{id}/messages
POST /api/v1/conversations/{id}/messages/stream
```

`/api/v1` 的 Conversation 列表、创建和历史接口复用现有业务 Service；消息发送及 SSE 使用 Agent V1 Graph。V1 响应兼容旧的 `run_id` 与 `message`，并扩展返回结构化 `plan`、`assumptions`、`warnings` 和 `usage`。现有 `/api/conversations` 在切换验收前保持原有行为。

A6 的临时 `POST /api/chat` 已由 Conversation API 取代并从应用中移除。当前唯一聊天写入入口是 `POST /api/conversations/{id}/messages` 及其 SSE 版本。A7 建立服务端权威的 Conversation / Message：前端只拉取历史用于展示，并在发送时提交当前 `content`；后端完成所有权检查、读取有限历史、上下文预算、system prompt 拼装和消息持久化。发送接口只返回本轮新增的 assistant 回复；客户端不能提交完整 history 或 system 消息，避免伪造 assistant 内容、绕过预算或跨用户读取。

`POST /api/conversations` 只负责创建 ConversationResource，不调用 Provider，也不保存 Message。请求必须携带首条 `message`，服务端只把它规范化并截取前 50 字符作为初始 title，不把该字段写成 Message；接口返回 `201 + ConversationResponse`。

首条与后续消息统一由 `POST /api/conversations/{id}/messages` 处理。后端完成 ownership 检查、读取有界历史、组装 system prompt、调用 Provider，并在同一事务中保存本轮 user/assistant Message；响应只返回本轮 assistant 回复。Message API 不判断是否首轮，也不修改 Conversation.title。AI 标题作为独立能力延后。前端负责自己的展示状态，包括发送中的占位和乐观更新，不能要求 Conversation API 代替 Message API 执行发送。

Message History 使用 Cursor 分页：`GET /api/conversations/{id}/messages?limit=20&cursor=...` 返回 `{items, has_more, next_cursor}`。首次请求读取最新页，`items` 按消息时间升序；后续请求只把不透明 `next_cursor` 原样传回，服务端按 `(created_at, id)` 稳定边界读取更早页，不依赖 offset 或“本页是否已满”。格式化错误、跨 Conversation 复用 cursor 返回 422。Conversation List 当前仍使用 `limit/offset`，后续独立迁移。

消息发送目前不做请求幂等。客户端因超时重试时可能重复调用 Provider 并产生重复消息；该风险在引入 `Idempotency-Key` 前必须显式保留。Conversation 与 Message 写接口都必须经过认证、Origin 检查和严格请求 DTO。

同一 Conversation 的并发发送也暂未串行化：多个请求可能读取相同旧历史并分别调用 Provider。A7.6 使用数据库 processing lease 让每个 Conversation 同一时刻只有一个发送者，冲突请求返回 409；Provider 调用期间不持有数据库连接，租约到期后允许崩溃恢复。

A8 复用同一 Conversation 语义增加 SSE，流式只改变传输和增量展示方式。A12 进一步治理长会话的分页、保留、摘要压缩与成本，不改变“后端拥有模型上下文”的所有权。

A8 SSE baseline、A7.6 Conversation 并发串行化以及 A7.4.1 的 Message Cursor 分页/直接缓存更新已经交付。A7.4.1 的创建与发送幂等键、响应丢失后的结果恢复和认证 mutation 对齐仍暂缓。当前 baseline 不自动重连、不自动重发，浏览器断线只表示结果未知；只有完成幂等键和事件恢复设计后，才能承诺可恢复的流式运行。

需要流式回答时，第一版可用 POST + `fetch()` 读取 `ReadableStream`。需要自动重连和任务恢复时，再演进为“POST 创建 Run + GET EventSource 订阅事件”。

### 10.4 文件

```text
POST /api/trips/{tripId}/attachments/upload-intent
POST /api/trips/{tripId}/attachments/complete
GET  /api/trips/{tripId}/attachments
GET  /api/attachments/{attachmentId}/download-url
```

### 10.5 WebSocket

```text
WS /ws/trips/{tripId}
```

## 11. 鉴权与安全

浏览器应用优先使用 opaque Session Cookie，而不是把长期 JWT 放进 `localStorage`。

登录成功时返回：

```http
Set-Cookie: session=<random-token>; HttpOnly; Secure; SameSite=Lax; Path=/
```

安全要求：

- 密码使用 Argon2id 哈希。
- 数据库只保存 Session token 的哈希。
- 所有 Trip、附件和 WebSocket 连接都检查成员权限。
- 修改数据的请求加入 CSRF 防护。
- 登录和 AI 接口做 rate limit。
- 不在日志中记录密码、Cookie、API Key 或完整私人文件内容。
- 服务端验证所有输入，前端验证不能替代服务端验证。
- 上传文件限制大小、MIME、数量和 object key。
- 防止 Prompt Injection 让模型越权调用工具。

## 12. 文件上传与 MinIO

MinIO 是可本地运行、兼容 Amazon S3 API 的对象存储。开发环境将文件存入 MinIO，生产环境可换成 S3。PostgreSQL 保存文件元数据，不保存大文件本体。

核心概念：

- Bucket：对象容器，例如 `travel-attachments`。
- Object Key：文件唯一标识，例如 `users/42/trips/8/uuid.pdf`。
- Presigned URL：具有有限权限和过期时间的临时上传或下载地址。

推荐上传流程：

```text
浏览器提交文件名、大小、MIME
→ FastAPI 检查身份、Trip 权限和文件限制
→ FastAPI 生成 Presigned URL 和随机 object key
→ 浏览器直接 PUT 到 MinIO
→ 浏览器通知 FastAPI 上传完成
→ FastAPI 向 MinIO 验证对象
→ PostgreSQL 保存 Attachment 元数据
→ 后台任务解析 PDF 或图片
```

MinIO 只负责保存文件，不负责病毒扫描、PDF 解析或文字识别。

## 13. 性能设计

先定义指标，再优化：

- 普通 API 本地环境目标 `p95 < 200ms`。
- 记录 AI Time To First Token 和完整生成时间。
- token 更新不触发整个页面重新渲染。
- 长消息列表和长行程列表使用虚拟化。
- 文件由浏览器直传对象存储。
- 用户取消或断开后取消上游 LLM 请求。
- 数据库外键和高频查询条件建立索引。
- 避免 N+1 查询。
- 所有请求记录 `requestId`，所有生成记录 `runId`。
- 设置 HTTP、数据库、工具和 LLM 超时。
- 只对幂等操作进行有限重试，并使用指数退避。

## 14. 测试策略

### 前端

- reducer 和 SSE parser 单元测试。
- MSW 模拟正常流、半途错误、慢流和取消。
- React Testing Library 验证消息和工具状态。
- Playwright 覆盖登录、创建 Trip、AI 流、上传和重连。

### 后端

- pytest 测试权限、Schema、Service 和 API。
- LLM Provider 及外部工具全部使用 fake/mock，并覆盖切换 Provider、超时和错误事件。
- 验证断开连接会取消生成。
- 验证错误不会留下永久 `running` 状态。
- 测试文件大小、MIME 和越权访问。

### Agent eval

- 从首次 Agent loop 开始维护可重复运行的固定场景，不等到项目末期再补“示例问题”。
- 最小场景集覆盖正常工具调用、参数缺失或非法、工具超时/失败、跨用户越权、Prompt Injection、达到最大步骤，以及前端取消。
- 每个场景记录输入、预期终止状态、工具轨迹、耗时、token 和成本；mock 模型用于稳定回归，少量真实 Provider smoke test 用于发现适配漂移。
- eval 用于证明可靠性和控制边界，不把模型措辞完全一致当作通过条件。

### 契约

FastAPI 自动生成 OpenAPI。使用 OpenAPI 生成 TypeScript client/types，并在 CI 中检查生成结果是否与后端契约同步。

## 15. 可观测性

结构化日志至少包含：

```text
requestId
userId（非敏感内部 ID）
tripId
runId
route
statusCode
durationMs
model
toolName
inputTokens
outputTokens
```

需要观察：

- API 错误率和延迟。
- SSE 中断率。
- AI 首 token 延迟。
- Agent 工具成功率。
- 每次 Run 成本。
- 文件上传和解析失败率。

## 16. 分阶段实施

### Phase 0：项目骨架

- 创建 React、FastAPI 和 PostgreSQL。
- 建立 `/healthz`。
- 配置本地代理和环境变量。
- 建立 lint、format、test 和 Docker Compose。

完成标准：浏览器调用 FastAPI 并显示健康状态。

### Phase 1：身份与权限基础

- 注册、登录、退出和 Session Cookie（已在 A 系列提前实施）。
- 建立后续 Trip、会话和 Agent 工具所需的身份边界。
- 定义成员权限检查原则。

完成标准：浏览器能恢复登录，未登录请求被拒，权限检查不依赖前端。

### Phase 2：最小文本聊天

- A6 曾通过临时 `POST /api/chat` 获得非流式答案；该入口已移除，当前所有聊天写入统一使用 Conversation API。
- 浏览器展示一次真实一问一答；刷新后暂不要求恢复历史。
- Route 只负责 HTTP；Chat Service 通过 Provider 接口调用模型。
- 使用 fake provider 验证成功、超时和上游失败；密钥只存在于后端 `.env`。

完成标准：从 Chat UI 到自己的 `/api`、Chat Service、Provider 和真实 LLM 的链路可用。

### Phase 3：会话内多轮与流式文本

- Conversation / Message 持久化；客户端点击 Conversation 后拉取历史用于展示。
- 客户端发送时只提交当前 user `content`，不提交完整 `messages` 历史；服务端从数据库读取权威历史。
- system prompt、消息数量、字符数和上下文预算由服务端控制；Provider 请求在 Service 层组装。
- 多轮语义稳定后，通过 SSE 提供增量文本、结束、取消和错误事件。

完成标准：刷新后可恢复同一 Conversation；连续多轮对话能引用前文；跨用户访问被拒绝；流式和非流式共享同一 Conversation 与上下文组装语义。

### Phase 4：Agent 工具与受控循环

- Provider 支持结构化工具调用，DeepSeek 默认、GLM / Gemini 可切换适配。
- A9.0 校准 token/context、prompt roles、采样参数、deadline、有限 retry 和幻觉边界。
- A9.1 接入一个只读天气工具，建立应用自己的 ToolCall/ToolResult 契约和 happy path。
- A9.2 单独覆盖非法参数、未知工具、工具 timeout/失败和稳定错误映射。
- A9.3 单独覆盖工具结果 Prompt Injection、来源 metadata 与 groundedness。
- LLM 基础概念（token/context、prompt roles、采样参数、deadline、有限重试、幻觉与评测）跟随 Tool Contract 和 Agent Loop 学习，不单独建立脱离工程证据的理论阶段。
- 本地模型部署不阻塞 Agent 主线，放到后续部署与模型选型步骤。
- 单个工具闭环稳定后，再扩展 Agent loop。
- Agent loop 状态机、最大步骤/时长/token、取消和终止状态。
- AgentRun / ToolCall trace、成本和延迟记录。
- 先接入本地 MCP Server 与应用 Tool Adapter，证明工具发现、调用、超时、断连和生命周期边界。
- 再扩展多工具路由与并行 ToolCall，随后接入远程 Streamable HTTP MCP 和工具事件 SSE。
- 在工具来源与协议稳定后补齐固定 eval 场景：正常、混合工具、失败、非法参数、达到上限、Provider 失败和取消。
- A10.6.2 拆成静态多 MCP 配置与认证两个小步：先建立多 Server 配置、独立 credential、总数上限和回滚，再补认证失败、重定向拒绝、异常脱敏与关闭清理。
- A10.6.3 再引入内置 YAML Loader；YAML 只写 Server、Transport、allowlist 和 `token_env`，真实密钥留在环境变量或 Secret Manager。
- A10.7 完成后优先做 A10.7.5 本地高德 MCP；补受控 stdio env 注入、只读工具 allowlist、真实本地 smoke 和失败路径，再进入 A10.8 Eval。
- A10.9—A10.12 暂时暂停：用户级 `McpCredentialProvider`、MCP OAuth、MCP Run 暂停恢复和用户自定义 Server 不阻塞 LangGraph Travel Planner 主线。
- 恢复这些阶段时必须保持原安全边界：用户专属连接不能共享固定认证头；用户自定义 MCP 先补 SSRF/DNS rebinding/私网地址/配额防护；OAuth 与 Run Resume 分开设计。
- A10.13 由 Phase 4L 取代：LangGraph 成为 Travel Planner V1 主开发线，但不替换当前 Provider、MCP Client、Registry、Trace 和 SSE 基础设施。

完成标准：Agent 能完成受控工具调用，失败和超限不会永久挂起，回归场景可重复运行。

### Phase 4L：LangGraph Travel Planner V1

从 G1 到 G8 逐步交付，不在一个 PR 中同时完成 State、LLM、工具、重规划、SSE 和 checkpoint。详细架构、职责边界、复用清单和每阶段验收见 8.8。

实施顺序：

1. G1：真实 LLM 需求提取，建立 Context、最小 State 和第一个可扩展 Graph。
2. G2：Python 应用默认值并校验需求，以 `RequirementGateResult` 表达可信请求或澄清结果。
3. G3：真实 LLM 按天生成 DayPlan，Python 负责日期、编号、标题、币种和费用汇总的确定性组装。
4. G4：Python 校验单日与最终计划，单日局部重试、全局定向修复和 warnings 终止。
5. G5：建立完整 `/api/v1/conversations` JSON API、lease 和原子持久化。
6. G6：增加 SSE 阶段事件、取消和断连处理。
7. G7：接入现有 Tool Registry / MCP 完成 Research。
8. G8：补齐生产级测试、Trace、成本、Checkpoint 基础并删除旧 Agent。

跨阶段要求：

- 每个阶段都可单独运行、测试、review 和回退。
- 旧 Agent 只在 V1 可运行前提供临时回退；G5/G6 完成真实规划和 API 验收后切换。
- 不建设永久双 Runtime 抽象；旧 Agent 切换完成后删除。
- Workflow 控制主流程，LLM 只负责特定节点的理解与生成。
- 预算、字段校验、必去景点覆盖和规划次数由确定性 Python 代码负责。
- 查询工具默认只读、幂等并受 allowlist、Schema、timeout 与 Run 总 deadline 约束。
- Checkpoint 只保存最小执行状态，不保存 DB Session、access token、Cookie 或完整敏感历史。

### Phase 5：RAG 知识检索

- 建立小型旅行知识库：解析、分块、metadata、索引和 Top-K 检索。
- 优先使用 PostgreSQL 全文检索 baseline；有明确语义检索需求后再引入 pgvector。
- 将检索封装为 Tool，返回带来源的片段；无结果、超时和权限过滤有稳定行为。

完成标准：固定 eval 集能检索正确资料，回答可追溯到来源，检索失败不会破坏 Agent 终止状态。

### Phase 6：Conversation 历史治理与长期记忆

- 为长会话增加稳定分页、保留策略、摘要压缩、成本与质量评估。
- 建立来源明确、可删除、可更新的 Memory；写入前遵守用户确认和敏感信息规则。
- 跨用户访问始终返回 404，不泄露资源是否存在。

完成标准：超长会话有可解释的压缩与降级策略；长期记忆按用户隔离；用户能查看、修正和删除记忆。

### Phase 7：Trip、私有知识与写入工具

- 当 `save_itinerary_item(trip_id, ...)` 和 Trip 私有 RAG 出现时，建立最小 Trip / TripMember。
- 所有带 `trip_id` 的读取、写入和工具执行都在 Service 层验证当前用户成员权限。

完成标准：伪造或跨用户 `trip_id` 无法操作资源；私有知识检索按 Trip 权限过滤；写入有确认和事务边界。

### Phase 8：文件上传

- MinIO、Presigned URL、进度和 Attachment。
- PDF 文本提取作为后台任务。

完成标准：上传不会经过 FastAPI 内存中转，失败可重试。

### Phase 9：WebSocket 协作

- Trip 房间、在线成员、投票和重连。

完成标准：两个浏览器窗口可实时同步投票和在线状态。

### Phase 10：工程与性能

- 补齐测试和可观测性。
- OpenAPI 类型生成。
- 消息虚拟化、数据库索引和性能报告。

### Phase 11：可选 SSR 专项

为公开 Trip 分享页增加 Next.js 或 React Router SSR，学习 HTML streaming、hydration 和 SEO。不要在核心 MVP 尚未闭环时引入第二个服务端渲染框架。

## 17. 面试能力映射

| 能力 | 项目证据 |
| --- | --- |
| React 状态设计 | 局部状态、服务端状态和流状态分层 |
| 网络基础 | REST、SSE、WebSocket、取消和重试 |
| 性能 | token 批处理、虚拟化、Profiler 数据 |
| 安全 | Cookie Session、CSRF、权限和上传校验 |
| 后端基础 | FastAPI、Schema、数据库事务和迁移 |
| AI Agent 工程 | Provider 隔离、tool contract、受控 loop、trace、eval、成本和安全边界 |
| Graph orchestration | StateGraph 编排、条件边、有限重规划、Checkpoint 与旧 Agent 安全清退 |
| 可靠性与评估 | 最大步骤/超时、终止状态、失败回归场景和可复查指标 |
| 文件系统 | Presigned URL、MinIO/S3、异步解析 |
| 测试 | MSW、Playwright、pytest、契约测试 |
| 架构判断 | 为什么 SSE 不用 WebSocket，为什么先单体 |

## 18. 面试叙述模板

> 我实现了一个 React + FastAPI 的 AI 旅行助手。REST 负责业务数据，SSE 负责 AI 单向流式输出，WebSocket 负责同行者实时协作，Presigned URL 负责文件直传。后端使用 opaque Session Cookie 鉴权，并通过 Provider 接口隔离 DeepSeek/GLM/Gemini 和供应商原始事件。Agent 使用 LangGraph 建立 Workflow + Agent 混合流程：LLM 负责需求理解和内容生成，Python 负责预算、约束校验和有限重规划。迁移过程中旧 Agent 只承担短期回退，V1 接入 Conversation 权限、lease、Trace 和 SSE 并完成验收后删除，避免永久维护双 Runtime。

## 19. 开始实现前的决策清单

- [x] 确认第一版只做单用户 Trip，不先做协作。
- [x] 确认前端使用 Vite SPA，SSR 放到后期专项。
- [x] 确认第一版 LLM 调用先非流式，再升级 SSE；DeepSeek 默认、GLM / Gemini 可切换。
- [ ] 确认本地使用 PostgreSQL 和 MinIO。
- [x] 确认认证使用 Cookie Session。
- [x] 确认直接建设 LangGraph Travel Planner V1；旧 Agent 只作短期回退，切换后删除。
- [ ] 定义首批 API Schema 和错误格式。
- [ ] 定义 SSE 事件联合类型。
- [ ] 定义 User、Trip、Message、Run、Attachment 表。
- [x] 为每个 Phase 写清可运行的验收场景。

这些决策随阶段推进持续确认；不要为了补齐清单回退重做已完成的基础设施。
