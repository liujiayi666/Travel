# Progress

> 本文件是 /tutor 和 /accept 的数据源：/tutor 按它教学，/accept 验收后更新它。
> 路线图：docs/architecture.md 第 16 节。

## 学习模式

手写关键代码加深理解：Codex 直接给标准架构、完整实现答案和文件清单，关键代码由我手动重写；开发与运行命令默认由我跑，明确委托的机械性 Git 操作由 Codex 执行。每步 /accept 验收通过才算完成。

## 目标与能力主线

学习目标是转向 AI Agent 工程，不以堆叠全栈功能为目标。后续每个 step 都应尽量落到下列能力之一，并在 /accept 中记录可复查证据。

| 能力 | 需要产出什么证据 |
|---|---|
| LLM Provider 边界 | 业务层不依赖供应商原始事件；用 fake provider 可测试切换与失败 |
| Tool contract | Schema 校验、权限检查、超时、错误返回和非法参数测试 |
| Agent loop | 明确状态机、最大步骤/时长/token、成功/失败/取消都能终止 |
| Graph orchestration | State、Node、Edge、条件路由、有限循环和终止状态可被单独追踪 |
| Checkpoint 与恢复 | 清楚区分 Graph 执行状态与业务消息；恢复重新校验 owner、lease 和短生命周期依赖 |
| Prompt injection 与权限 | 越权、恶意工具参数和跨用户访问都有拒绝用例 |
| Trace 与成本 | 可查看 run/tool 轨迹、耗时、token 和失败原因 |
| Eval | 固定场景集覆盖正常、工具失败、越权、达到上限和可接受降级 |

这些能力从首次接入 LLM 开始逐步建立，不等到所谓“Agent 阶段”才开始。

## Session 记录

| # | 日期 | 内容 |
|---|---|---|
| 1 | 2026-10-15 | 模式确立：mentor 模式 + /tutor /accept skill + 参考骨架入库 |
| 2 | 2026-10-16 | P0-6 backend 容器化（插入步）+ 部署路线图（docs/deploy.md） |
| 3 | 2026-10-23 | 路线调整：认证优先；完成 User / AuthSession 模型和首份 Alembic 迁移 |
| 4 | 2026-10-27 | 完成 Cookie Session Route、统一错误映射与 Origin 校验 |
| 5 | 2026-10-28 | 完成公共 App Shell、Chat 动作级认证弹框与按会话隔离的草稿状态 |
| 6 | 2026-10-29 | 路线调整：先打通单轮 Chat 与 Provider，再加入只读工具和资源权限 |
| 7 | 2026-11-03 | 路线重排：先完成可用文本对话与多轮上下文，再进入流式、Tool、Agent Loop、RAG 和长期记忆 |
| 8 | 2026-11-04 | 路线调整：前端只拉取和展示历史；后端持久化 Conversation 并在调用 LLM 前组装有预算的上下文，随后再做 SSE |
| 9 | 2026-11-04 | 完成 A6 单轮 Chat 端到端闭环验收，并明确 Provider 内部请求错误与上游错误的边界 |
| 10 | 2026-11-04 | 完成 A7.1 Conversation / Message 持久化模型、约束、索引与级联测试 |
| 11 | 2026-11-05 | 完成 A7.2 Conversation 列表与 Message 最近一页读取 API，验证服务端所有权过滤和稳定顺序 |
| 12 | 2026-11-05 | 路线修正：A7.3 Conversation 创建 → A7.4 前端真实列表/New Chat/历史 → A7.5 消息发送与服务端上下文 |
| 13 | 2026-11-06 | 完成 A7.3 Conversation 创建 API，明确 title 属于 Conversation、Message 不判断首轮也不修改 title |
| 14 | 2026-11-11 | 完成 A7.4 前端真实会话列表、New Chat、历史加载与错误/会话竞态处理；后续优化幂等重试和显式分页协议 |
| 15 | 2026-11-11 | 路线调整：A7.4.1 runtime 一致性延期但不取消；先基于已有 A7.5 基础链路完成一个学习级 A8 SSE 最小切片，之后再做 A7.6 并发串行化与 A7.4.1 事务一致性 |
| 16 | 2026-11-13 | 完成 A8 SSE 流式文本最小切片、显式 Stop、跨 Conversation 后台继续与异步资源关闭链；后端 99、前端 85 tests、lint 与 build 通过 |
| 17 | 2026-11-16 | 完成 A7.6 Conversation processing lease 与 token fencing；并发请求 409、过期接管、失败/Stop 释放和迟到写入拒绝均由真实 PostgreSQL 测试覆盖 |
| 18 | 2026-11-16 | 路线调整：A7.4.1 Runtime 一致性继续暂缓，主学习线切换到 A9 Tool Contract 与单工具闭环 |
| 19 | 2026-11-16 | 将 LLM 基础、超时/重试、Function Calling、Prompt Injection、幻觉和评测并入 A9/A10，避免理论课脱离 Agent 主线 |
| 20 | 2026-11-16 | 学习模式调整：Codex 直接给标准架构与完整实现答案，用户手动重写关键代码；review 直接指出差异和修复方案 |
| 21 | 2026-11-17 | 完成 GitHub Actions Backend/Frontend 并行质量门禁；PR #25 合并为 `6a9cbc2`，两个 job 实测通过 |
| 22 | 2026-11-17 | 完成 A9.0/A9.1 验收：LLM 基础边界、应用 ToolCall/ToolResult 契约与天气单工具 happy path；PR #24 合并为 `a949b07` |
| 23 | 2026-11-18 | 完成 A9.2 验收：ToolError HTTP 映射、只读 retry、wall-clock 超时和可恢复 ToolResult；PR #28 合并为 `ecef431` |
| 24 | 2026-11-18 | 完成 A9.3 验收：Prompt Injection 信任边界、外部字段约束、provenance 与 grounded smoke；PR #29 合并为 `b717cf2` |
| 25 | 2026-11-18 | 完成 A10.1 验收：受控多步 Agent loop、allowlist 与 max_steps 终止顺序、稳定超限映射和取消/lease 边界；commit `038d9a9` |
| 26 | 2026-11-19 | 完成 A10.2 验收：Provider usage 归一化、累计 token 预算、成本估算、超限前置终止与稳定错误映射；commit `a3ddfd4` |
| 27 | 2026-11-25 | 完成 A10.3 验收：AgentRun/ToolCall 持久化、全终态生命周期、失败 runId 和 owner-scoped trace 查询；commits `9c9f88e`、`e8715a6` |
| 28 | 2026-11-27 | 完成 A10.4.1/A10.4.2a/A10.4.2b1 验收：MCP stdio Server、Client/Adapter 边界、完整目录与 allowlist、Manager 生命周期和失败回滚；commit `1676e64` |
| 29 | 2026-11-30 | 完成 A10.4.2b2a 验收：McpToolManager 接入 ToolRuntime 与 FastAPI lifespan，MCP/天气工具合并进 Registry，启动失败与 LIFO 关闭顺序有测试；commit `56c8e33` |
| 30 | 2026-11-30 | 完成 A10.4.2b2b 验收：Conversation API 经 fake Provider 和真实 McpToolAdapter 完成 MCP ToolCall、ToolResult 回填、二次 completion、Trace 与原子持久化；commit `1211850` |
| 31 | 2026-11-30 | 完成 A10.5.0/A10.5.1 验收：可信 AgentRuntimeContext、服务端当前日期注入、Provider 多 ToolCall 归一化与单调用兼容链路；commits `bf6f15f`、`1f9973b` |
| 32 | 2026-11-30 | 完成 A10.5.2 验收：多 ToolCall 全量预检、每步调用上限、call ID 唯一性、稳定串行执行、Trace 顺序与失败无半轮持久化；commits `fce5ead`、`d987c3b` |
| 33 | 2026-11-30 | 完成 A10.5.3 验收：显式并行安全策略、MCP 默认串行安全白名单、只读批次并行、兄弟任务取消、deadline 清理和稳定结果顺序；commit `be0a02a` |
| 34 | 2026-11-30 | 完成 A10.6.1 验收：Streamable HTTP MCP transport、本地 HTTP Server、URL 安全校验、连接错误映射和真实 HTTP 发现/调用契约测试；commit `2745615` |
| 35 | 2026-11-30 | PR #38 后续加固：并行 caller cancellation 优先级、地点推荐 grounded 约束和 Compose 可选本地 env；commits `11c88e7`、`708ad82`、`cdfe44e` |
| 36 | 2026-12-01 | 路线细化：把外部多 MCP 架构草案收敛到 `docs/architecture.md`；拆分静态多 Server 配置、认证、内置 YAML、用户凭证、OAuth、Run 暂停恢复和用户自定义 Server |
| 37 | 2026-12-01 | 完成 A10.6.2a 验收：多个静态远程 MCP、每 Server 独立 token、全局工具上限、双 HTTP Server 真实调用与启动失败回滚；commit `08a221f` |
| 38 | 2026-12-01 | 完成 A10.6.2b 验收：禁止重定向、认证失败与超时分类、异常脱敏、header 注入校验和 token 不泄漏测试；commit `f8a9aad` |
| 39 | 2026-12-01 | 完成 A10.6.3 验收：YAML 成为唯一内置 MCP 配置源，env 只解析独立密钥，删除 env JSON 双配置路径；commit `d3a4786` |
| 40 | 2026-12-01 | 路线调整：A10.9—A10.13 暂停；A10.7 验收后优先接入本地高德 MCP（A10.7.5），再完成 A10.8 Eval |
| 41 | 2026-12-02 | 完成 A10.7 验收：Provider 流式 ToolCall/usage、单一 Agent Loop、Tool 生命周期 SSE、前端进度、真实 AgentRun ID；commits `ccf91be`—`84bee3f` |
| 42 | 2026-12-02 | 完成 A10.7.5 验收：本地高德 MCP、受控 env、按 Tool 文本 JSON 归一化、Gemini 无 index ToolCall 兼容和真实地图问答；commits `77ec4a9`—`f920c94` |
| 43 | 2026-12-02 | 完成 A10.8 验收：统一 typed Eval Catalog、16 个确定性 Case、JSON/HTML 分数报告、MCP/取消/deadline 回归和 mutation 证据；PR #40/#41 合并为 `48ca443`、`eac8a7e` |
| 44 | 2026-12-02 | 完成 UI-1 验收：建立应用级语义 Design Tokens、石墨灰主题、对比度与触控基线；commit `6398acb` |
| 45 | 2026-12-04 | 路线调整：LangGraph 成为 Travel Planner Agent V1 主开发线；A10.13 从可选对照实验改为 L0—L8，手写 Runtime 保留为 Legacy |
| 46 | 2026-12-04 | 路线收敛：不再建设长期双 Runtime；直接实现 Agent V1，旧 Agent 只作短期回退，V1-6 切换后删除 |
| 47 | 2026-12-04 | 路线细化：V1 按 G1—G8 增量扩图，每个 State 字段对应真实数据流；API 使用 `/api/v1/conversations` |
| 48 | 2026-12-04 | 完成 G1 验收：真实 Provider 结构化需求提取、Context/State 边界、ToolCall 失败矩阵和可执行 LangGraph Studio 入口；commit `69c0c1e` |
| 49 | 2026-12-04 | 完成 G2 验收：Planner 本地默认配置、可信 TravelRequest、assumptions/issues 门禁、统一 RequirementGateResult 与完整成功/澄清/失败测试；commit `2ab8dcc` |
| 50 | 2026-12-04 | 完成 G3 验收：按需求状态条件路由、真实 Provider 生成逐日候选行程与费用分项、自动分配模型调用步骤；commit `c561a9b` |
| 51 | 2026-12-04 | 完成 G4 验收：逐日规划、Python 组装、单日/全局校验、有限定向修复、Provider 预算预检与显式配置来源；commit `7eeb052` |
| 52 | 2026-12-07 | 路线确认：采用“手写建立心智模型 → 框架替换通用基础设施 → 永久保留业务与安全边界”；首个候选为隔离验证 LangChain Responses Provider adapter，通过后再逐步替换，不一次性重写 Planner |
| 53 | 2026-12-08 | 完成 G4.5 验收：LangChain-native Responses/工具/结构化/流式、DeepSeek/GLM 双 smoke、安全流式重试、预算与配置回归；commit `f0ffa24` |
| 54 | 2026-12-11 | 新开独立 Travel Concierge Agent 学习线：完成多轮 Checkpointer、Store 偏好、AG-UI Token SSE、Conversation/Message 持久化、AgentRun 生命周期、Checkpoint/DB 游标对账和数据库 Message ID；Phase 2 Step 2.1 结构化 Memory 测试已进入红灯阶段 |
| 55 | 2026-12-11 | 完成 Phase 2.1—2.3：三段式 TravelProfile、结构化 Patch、自动 Memory 提取、Memory Candidate 与相关字段检索；饮食偏好的稳定 ID、冲突覆盖、删除和过敏规则延期，主线进入 Context Compression |
| 56 | 2026-12-11 | 完成 Phase 2.4：使用 LangChain `SummarizationMiddleware` 压缩上下文，验证摘要消息、最近消息保留、下一轮摘要恢复和阈值以下不调用摘要；主线进入 Phase 3 Function Calling |
| 57 | 2026-12-14 | 完成 Phase 3 Tool 主线：create_agent Tool Loop、手写 AG-UI Tool 生命周期、错误与调用限额、共享 `app/tools`、Open-Meteo 天气/地点 Provider、可信当前时间和真实 smoke；明确不接入 LangGraphAgent，继续维护手写 Adapter |
| 58 | 2026-12-15 | 清理旧手写 MCP 与未注册的 attractions 原型；旧实现归档到 tag `archive/legacy-mcp-v1`，高德 MCP 改用官方 `langchain.mcp.MCPAdapter + ClientGroup`，并补充新运行时测试 |

## Travel Concierge Agent（独立学习线）

> 基线：从 `origin/main` 的 `09e1eff` 创建 `feat/concierge-agent`。该学习线与现有 Planner 的数据与代码边界隔离，仅复用认证、Conversation、LLM Provider 和基础设施。

### 已完成

- Step 1.1 State：`messages + add_messages`，验证追加与同 ID 替换。
- Step 1.2 Node/Graph/Runtime：`ConciergeContext`、单 `respond` Node、`START → respond → END`。
- Step 1.3 多轮消息：同一 Thread 只传新消息，模型收到完整历史。
- Step 1.4 Checkpointer：InMemory 与 PostgreSQL 均验证；相同 Thread 恢复，不同 Thread 隔离。
- Step 1.5 Store 基础版：按 `user_id` 隔离，跨 Thread 共享偏好，PostgreSQL Store 重连恢复。
- Step 1.6 整体集成：将 Concierge Graph 接入 FastAPI lifespan，并保留独立 Store/Checkpointer。
- 提前完成 AG-UI Streaming：`stream_mode="messages"`、`AIMessageChunk`、文本生命周期事件和 SSE。
- Conversation 所有权与 lease：处理 404、409、422，失败和取消均释放 lease。
- AgentRun 生命周期：成功 completed、失败 failed、取消 cancelled。
- Message 持久化：数据库为产品消息事实来源，成功轮次原子写入 user/assistant。
- Checkpoint/数据库对账：`last_persisted_message_id` 游标；陈旧 Checkpoint 从数据库最近历史重建。
- Message ID 一致：流式事件、AgentRun 关联和最终 Snapshot 均使用数据库 Message ID。
- Snapshot 后置失败处理：数据库已提交时跳过 Snapshot，但保持 completed 和 `RUN_FINISHED`。

阶段验收证据：结构化 Memory 改动前，`tests/concierge` 为 33 passed，Pyright 0 errors，Ruff 通过。

### Phase 2.1—2.3 已完成

- 三段式 `TravelProfile`：`preferences / facts / history`。
- 版本化 Store namespace：`("users", user_id, "travel_profile", "v1")`。
- 结构化 `TravelProfilePatch`：新增偏好、覆盖事实、追加历史。
- 确定性 Patch 合并：列表去重、分区独立写入、用户隔离。
- 自动 Memory 提取：最新用户消息经 Structured Output 生成 Patch。
- Memory 提取失败降级：不阻断正常聊天。
- Memory Candidate：把非空画像字段转换成稳定 Candidate ID。
- 相关 Memory 检索：LLM 只选择 Candidate ID，Python 校验并过滤。
- 最终 Memory Context：只注入当前问题相关字段，而不是完整画像。

### Deferred TODO：Memory Update 与冲突处理

当前 Patch 只支持新增和标量覆盖，以下能力暂缓，不阻塞主线：

- 饮食限制与食物偏好分离。
- 稳定 food key，例如 `cilantro`、`spicy_food`。
- `remove_*` / `replace_*` Patch 操作。
- 新旧偏好冲突时“最近明确表达优先”。
- 过敏等约束不能被普通 `like` 偏好静默覆盖。
- 不存在的删除 ID 必须拒绝或安全忽略。
- `home_country / home_region / home_city` 等地点层级规范化。

恢复该 TODO 时，必须先设计冲突规则和测试，再允许自动删除或覆盖敏感事实。

### Phase 2.4 已完成

- 使用 LangChain `SummarizationMiddleware`，不自建摘要 Node。
- 通过 `create_agent` 接入模型调用和中间件。
- 超过消息阈值时生成 summary HumanMessage。
- summary 使用 `lc_source="summarization"` 标记。
- 保留最近消息，压缩后的 messages 写回外层 Checkpoint State。
- 下一轮继续使用该摘要。
- 阈值以下不执行摘要调用。

### Phase 3 已完成

- Function Calling 使用 LangChain `create_agent`、`bind_tools` 和 ToolNode，不手写第二套 Agent Loop。
- 手写 AG-UI Adapter 支持文本与 ToolCall 生命周期；`TOOL_CALL_START / ARGS / END / RESULT` 与数据库 assistant Message ID 保持独立。
- Tool 参数错误由 ToolNode 转成可恢复 `ToolMessage`；未知异常 fail closed。
- `RecoverableToolError` 只允许显式领域错误进入安全 ToolMessage。
- `ModelCallLimitMiddleware` 与 `ToolCallLimitMiddleware` 使用 `exit_behavior="error"`；工具上限为最终回答保留一次模型调用。
- 共享 Tool 位于 `app/tools/`：预算、地点、天气、错误和 registry。
- Open-Meteo PlacesProvider 提供标准名称、坐标和时区；WeatherProvider 复用 PlacesProvider 后再查询 forecast。
- `country_code` 已贯穿 `search_places`、`get_weather_forecast`、WeatherProvider 和 PlacesProvider；同名城市按 ISO 两位国家码过滤。
- 旧手写 MCP Client/Manager/Adapter 已归档到 tag `archive/legacy-mcp-v1` 并从开发树移除；高德 MCP 改用官方 `langchain.mcp.MCPAdapter + ClientGroup + MCPConfig`，由服务端 allowlist 只暴露搜索与详情 Tool。
- 天气 Provider 覆盖请求 timeout、整体 operation timeout、408/429/5xx 有限重试、非重试 4xx、非法 JSON 与响应长度校验。
- ConciergeContext 注入服务端可信当前时间与 IANA 时区，相对日期不依赖模型记忆。
- 真实 Open-Meteo smoke 成功：Fukuoka 解析为福岡市，返回 2026-12-20 最低 7.1°C、最高 10.5°C、降水概率 100%。
- 明确决策：不迁移到 `LangGraphAgent`，继续使用现有手写 AG-UI Adapter；Reasoning、Interrupt、HITL 仅在真实需求出现时重新评估。
- 当前工程证据：backend 273 passed（旧手写 MCP 测试已随归档移除）、Pyright 0 errors、Ruff 全通过。

### 后续阶段

- Phase 3.1：Function Calling 基础闭环 — ✓
- Phase 3.2：Tool 与 Graph/Agent 集成 — ✓
- Phase 3.3：天气、地点和景点旅行工具 — 天气、地点 ✓；景点后续
- Phase 3.4：Tool 参数、超时、异常和可信结果 — ✓
- Phase 4：多 Node、条件路由、有限循环与 HITL。
- Phase 5 剩余：Tool/Reasoning/Interrupt AG-UI 事件、结构化旅行输出。
- Phase 6：完整 Trace 验证、Debug 和旅行咨询 Eval。

## 易错本

（/accept 验收时记录典型错误，开工前先扫一遍）

- LangGraph 的特殊入口必须使用 `START` / `END` 常量；写成字符串会创建未知节点并在 `compile()` 失败
- Graph 条件路由只读 `RequirementGateResult.status`；不要在路由函数里重新推断目的地或预算，否则业务门禁会出现第二个真相来源
- `request_ready` 但没有 `TravelRequest` 是 Graph 不变量损坏，应抛 `RuntimeError`；不能降级成普通用户澄清
- 结构化输出节点必须要求模型提交注册的 ToolCall；`tool_choice="auto"` 允许模型返回普通文本，不能证明结构化契约已被执行
- Provider 返回空响应或非法 ToolCall JSON 属于 `LlmProviderError`；拿到合法 ToolCall 但参数不满足 Pydantic 模型才是 `StructuredOutputError`
- 模型调用步骤由 Trace 按实际调用递增，Node 只提供稳定 `node` 名称；硬编码 `step=2` 会在插入节点或有限修复循环后失真
- 结构化输出 Tool 是契约，不是可执行 Tool；ToolCall 只表示模型提交参数，不代表服务器必须执行同名函数
- 模型提取 DTO 与可信领域对象不能靠同名字段自动透传；`model_dump()` 后动态转换会让新增字段意外破坏 `extra="forbid"` 的最终模型，应使用显式 mapper
- 缺目的地是正常领域结果，应返回 `issues + needs_clarification`；普通文本、错误 Tool 或非法参数才是 `StructuredOutputError`，不能用用户澄清掩盖 Provider 契约失败
- Graph State 只保存业务结果，Planner 默认配置属于 `PlannerContext` 的运行依赖；配置进入 State 会污染可持久化状态，Node 直接读全局配置会破坏测试注入与模块复用
- 同一个门禁字段组不要在 function Result、Node update 和 State 中重复展开；用一个 `RequirementGateResult` 契约组合 Graph State
- `__init__.py` 的 eager re-export 会在导入任意子模块时执行；内部应用包默认保持空文件，避免无意加载和编译整张 Graph
- Pydantic `mode="before"` validator 接收未校验的原值；参数标成 `object` 时，必须先做运行时 `isinstance` 收窄，非字符串应原样交回 Pydantic 处理
- `context_schema` 会让 Pydantic 序列化 Context 类型；不可序列化的 Provider 依赖改用 `StateGraph[TravelState, PlannerContext]` 显式泛型声明 Context，运行时仍通过 `ainvoke(context=...)` 注入
- `APP_ENV` 是业务环境，`CONFIG_SOURCE` 是配置来源，两者不能绑定；部署的 development 环境仍可能由容器环境变量提供配置
- 进程环境变量的优先级高于 dotenv，修改 `.env` 后不仅要重启进程，还要确认启动环境没有旧同名变量；Studio、API 和测试 runner 是不同进程
- Provider 单次输出上限与 Planner 任务输出预算必须分层，并在创建 Context/启动 Studio 时校验 `task_budget <= provider_limit`；不能静默 clamp 后继续生成
- 派生集合的上限要从业务上限推导；30 天 × 每天 5 条 planning notes 再加默认币种说明，不能继续沿用与业务状态不一致的固定 80 条
- Studio 启动日志必须按 `<service, provider, model, max_output_tokens, source, dotenv_path, api_key_configured>` 输出最终配置，否则进程环境覆盖和旧进程只能靠猜
- fetch 非 2xx **不会**进 catch（只有网络层失败才 reject）→ 先查 `response.ok` 再 `json()`
- HTTP 层状态和应用层 body.status 是两回事：后端上报 degraded = 后端在工作，不是请求失败
- 端口是一对约定：改 uvicorn `--port` 必须同步 vite proxy target；不确定就 `lsof -i :端口` 查
- compose 的 published 端口改动必须同步 backend/.env 连接串；挂载路径要匹配镜像版本的目录布局（pg18 → `/var/lib/postgresql`）
- 配置在进程启动时读取：改 `.env` 后必须重启进程（uvicorn --reload 只监听 .py，不监听 .env）；改了配置页面没变，先怀疑没重启
- 排查"连不上"类问题的顺序：服务侧真相（compose ps / curl）→ 绕过吞异常的中间层做直连测试 → 查进程实际配置
- base image tag 必须匹配 requires-python（写了 3.9 而项目要 3.12，uv sync 直接炸）
- uv 两套接口别混：`uv pip`（吃 requirements 格式文件）≠ `uv sync`（自动找 pyproject+lock，不接 `-r`）；`.venv` 不在系统 PATH，容器里跑命令要 `uv run` 前缀
- Docker Desktop 的代理/mirror 设置要点 Apply & restart 才落盘；它不继承系统/浏览器代理
- 容器间互访：服务名=主机名 + 容器内部端口；published 端口只在宿主机上有意义
- 国内直连 docker.io 是 DNS 污染（解析到假 IP）→ 走代理或 registry-mirror
- SQLAlchemy 类型参数属于类型构造器：写 `String(320)`、`DateTime(timezone=True)`，不是 `Column` / `mapped_column` 的额外参数
- `Base` 是应用自定义的 DeclarativeBase；模型从 `app.core.db` 引入它。只有模型模块被导入后，表才注册进共享的 `Base.metadata`
- Ruff format 不整理 import；`I001` 用 `ruff check --fix`。Python 缩进决定语法结构，文件无法解析时格式化器不会猜修复意图
- Alembic 的 Ruff `console_scripts` runner 找不到 Ruff 的 Python 入口；仓库使用 `exec` runner，并同时执行 `ruff check --fix` 和 `ruff format`
- `PasswordHash.recommended()` 是类方法，不是 `PasswordHash().recommended()`；Argon2id 是 `pwdlib` 当前推荐哈希器
- `hashlib.sha256()` 接收字节而不是字符串；`digest()` 是 32 字节，`hexdigest()` 是便于存 `VARCHAR(64)` 的 64 字符摘要
- Session token 使用 32 字节（256 位）安全随机数，不是 32 位；`random` 不是密码学安全随机源
- SQLAlchemy 异步功能依赖 `greenlet`，项目需要声明 `sqlalchemy[asyncio]`；psycopg 异步 URL 使用 `postgresql+psycopg_async://`，Alembic 再转回同步驱动
- Pydantic `mode="before"` validator 收到原始输入，字段类型尚未生效；需要字符串方法时先检查类型，或把 validator 放到 after 阶段
- `display_name` 需要 before validator 先 strip 再校验长度；密码不能 strip，使用 after validator 只拒绝全空白输入
- `@pytest.mark.anyio` 只控制异步测试的事件循环，不会自动连接数据库；真实入库来自测试中创建 Engine 并执行 Service
- 数据库集成测试必须在隔离的 `travel_test` 数据库运行；随机测试数据与 `finally` 清理只能作为补充，不能防止误用开发库
- SQLAlchemy 包装数据库错误为 `sqlalchemy.exc.IntegrityError`，不是直接捕获底层 `psycopg.IntegrityError`
- VS Code 从仓库根目录自动导入时可能生成 `backend.app.*`；后端运行时的工作目录是 `backend/`，必须使用 `app.*`
- FastAPI 传统 `Depends()` 默认参数会触发 Ruff B008；依赖声明应放进 `Annotated`，依赖仍在每个请求执行
- 同一缺失 Cookie 对不同接口语义不同：`/me` 必须 401，`/logout` 已处于目标状态，应保持幂等并返回 204
- 404 表示路由没有匹配；先确认实际运行的进程/容器和目标模块，再排查认证中间件或 dependency
- 测试环境保护不仅要设置隔离库，还要在收集用例前校验实际数据库名；统一命令入口与分 stage 编排是后续课题
- 草稿放在 Composer 局部 `useState` 会随 Chat 切换复用或组件卸载而丢失；跨 Chat 草稿应按 `chatId` 提升到稳定 Provider
- 401 表示凭证无效或过期，应映射为 `anonymous`；500、网络失败和响应解析失败表示认证状态无法确认，应进入 `error`，不能伪装成未登录
- 前端登录弹框只负责用户体验，不是权限边界；即使绕过 UI，后端仍必须独立拒绝未认证请求和越权资源访问
- URL 参数属于不可信外部输入，不能直接作为普通对象属性读取：`toString`、`__proto__` 会命中原型链。键值存储使用 `Map`，并限制外部 ID 到已知合法集合
- Pylance 类型错误不等于运行时报错，Python 不会替我们检查注解；`append` 当前能跑不能证明消息契约正确，必须修类型边界而不是用“能运行”验收
- API 边界错误要先分层：客户端 Schema 不符是 422，内部构造出非法 LLM 请求是 500，Provider 未配置是 503，上游调用或响应异常是 502，等待 Provider 超时是 504
- 密钥不提交 Git 只是最低要求；浏览器代码、响应、日志和工作区都对使用者和调试工具可见，API Key 只能由后端运行环境读取
- 模块级可变 history 会跨用户和并发请求共享，即使测试里能 mock 也不能作为会话存储；Conversation 必须使用请求级查询和所有权过滤
- Alembic autogenerate 只生成差异草稿，不能可靠检测 CheckConstraint、trigger、view 或数据迁移；生成后必须人工补全并验证 upgrade/downgrade
- 只为副作用存在的模型 import 会被 Ruff `F401 --fix` 删除；集中模型注册入口需要明确 `# noqa: F401`
- PostgreSQL `now()` 在同一事务内返回相同事务时间；需要严格消息顺序时应显式写入递增时间，或增加独立 sequence 字段
- 数据库外键负责完整性和级联删除，ORM relationship 只负责对象导航；没有对象导航需求时可暂不添加 relationship，避免跨模块 mapper 加载耦合
- `get_current_user` 只证明登录身份；资源级授权必须把当前 `user_id` 放进查询条件，不能只按资源 ID 查询后再相信调用者
- 路由不存在的 404 body 是 `{"detail":"Not Found"}`；业务资源不存在/非 owner 使用统一业务 404，不能把两种问题混为一谈
- Pydantic Response DTO 的字段类型必须与 ORM 一致：UUID 不能写成 `int`，从 ORM 映射还需要 `from_attributes=True`
- Query 的默认值必须满足自身约束，例如 `default=0, ge=1` 会让正常请求直接返回 422；参数边界和默认值要成对检查
- 不要让 Message Service 通过“历史是否为空”判断首轮并顺便修改 Conversation.title；title 是 Conversation 元数据，应由 Conversation 创建请求中的首条 message 生成，Message 只负责发送与保存本轮消息
- 单条 Conversation 返回 404 只代表当前读取资源不可用，不能据此清除全部 `conversations` query；URL、其他会话缓存和账号状态都不应被连带重置
- POST 已在服务端提交但响应丢失属于“结果未知”，普通客户端重试可能重复创建 Conversation、重复写入 Message 并再次调用 LLM；必须用稳定幂等键消除歧义
- 已加载分页数据后的 next-page 错误与首次加载错误语义不同；前者应保留历史并只允许重试更早消息，不能把整页和 Composer 一起禁用
- SSE 的 HTTP 200 只表示流已经建立，之后不能再改响应状态；完成和失败必须通过应用事件表达，不能把流中错误伪装成新的 HTTP 4xx/5xx
- `AbortController.abort()` 会先触发客户端取消错误，因此必须先把 ChatRun 原子迁移到 `cancelled`；否则后续 catch 可能把用户主动停止误判为 Provider/网络失败
- React 组件卸载只结束当前 UI 订阅，不代表用户取消 ChatRun；Controller 和 stream 必须由应用级 runtime 持有，切换 Conversation 不应 abort
- `AsyncIterator` 不保证有 `aclose()`；代码依赖关闭能力时应声明 `AsyncGenerator`，并用 `aclosing` 逐层传播 Route → Service → Provider 的取消
- Python `async for` 不会因为外层 async generator 提前关闭就自动关闭内部 iterator；缺少显式关闭链会让上游模型请求在用户 Stop 后继续消耗 token
- Lease 解决“谁在一段时间内拥有 Conversation”，fencing token 解决“lease 过期后的旧执行者不能继续写入”；只有 lease 仍可能发生旧任务复活覆盖新任务
- 获取 lease 必须用单条带空闲/过期条件与 `RETURNING` 的原子 UPDATE；先 SELECT 再 UPDATE 会产生典型 check-then-act 竞态
- SQLAlchemy Session 可能返回 identity map 中的旧对象；行锁读取 fencing 字段时必须 `populate_existing=True`，否则旧 token 会绕过校验
- 释放 lease 必须同时匹配 `conversation_id` 与 `processing_token`；只按 conversation 清理会让旧 owner 误删新 owner 的租约
- 调用 Provider 前必须进入 `try/finally`；否则 Provider 在进入释放逻辑前抛错时，Conversation 会被锁到 lease 过期
- `ToolTimeoutError` 不是内置 `TimeoutError`；工具自身 timeout 会保留 Tool 错误边界，只有整体 AgentRun deadline 才转换为 `LlmTimeoutError`
- 字符数不等于 token 数：中英文 tokenizer 不同，角色 framing、ToolDefinition、ToolCall、ToolResult 和预留输出空间都会消耗 context
- Open-Meteo geocoding 的 `language` 不只控制返回文案，也参与名称索引匹配；中文地点用 `language=en` 可能返回空结果
- A9.1 的工具只接在非流式 `/messages`；浏览器 SSE `/messages/stream` 尚未支持工具，页面里的回答不能默认当成 ToolResult 证据
- 模型不知道可靠的服务端当前日期；相对日期与预报范围必须由服务端提供 today，不能依赖模型内部日期认知
- GitHub Actions workflow 只对包含它的 base/head 生效；旧 PR 需要先合入 workflow，再把最新 main merge/rebase 到功能分支才能得到 required checks
- `max_steps` 表示最多多少次 LLM 决策，不是最多执行多少次工具；最后一步仍提议工具时没有后续回答预算，合法工具也不能执行
- 最后一个工具提议仍必须先过 Registry allowlist：未知工具应稳定返回 ToolNotAllowed，不能被步数上限错误覆盖
- Agent 错误与 Tool 错误要放在各自单一模块；同名异常定义在两个模块会产生不同继承体系，HTTP handler 捕获不到另一份类型
- `CancelledError` 不会被 `except TimeoutError` 捕获，会穿过 `run_agent()`；`send_message()` 的 shield `finally` 负责清理 lease，且因未到 persist 步骤不会写入半轮 Message
- 非流式 Provider 响应必须带可验证 usage；缺少 usage 时 fail closed，不能把未知成本伪装成 0，也不能用字符数替代供应商 tokenizer
- Agent 多步 input token 会因每轮重复发送历史而重复计费，必须累计所有模型调用；只检查最后一次 usage 会低估成本并绕过预算
- Token 预算必须在收到响应后、执行该响应提议的工具前检查；否则已超限的 Run 仍可能产生额外成本和不可撤销副作用
- 成本价格必须 input/output 成对配置；无法配置时记录 `None`。当前响应可能让 Run 有一次由 `max_tokens` 限制的有界超额，不能宣称本地字符估算可精确预检 token
- AgentRun 属于 Conversation，不属于 Message；Run 在 Message 之前创建，失败和取消 Run 可以没有 Message
- trace helper 应 transaction-neutral：只 UPDATE/INSERT + flush，不自行 commit/rollback；由 Conversation Service 决定事务边界
- 失败响应必须携带已创建 Run 的 `runId` 和 `X-Agent-Run-Id`，否则用户只能通过数据库或服务端日志猜定位键
- Trace 只保存状态、usage、成本和 ToolCall 摘要；不保存 Prompt、回答正文、工具参数/结果正文、Cookie 或 lease
- `GET /api/runs/{runId}` 必须同时校验当前用户与 Conversation owner；不存在和非 owner 统一 404，UUID 不是授权机制
- Prompt 不是权限边界；即使模型被工具文本诱导，服务端仍靠工具 allowlist、`tools=()` 和当前 Session 身份限制可执行动作
- Schema 只约束结构和类型，并丢弃未声明字段，不能“净化”允许字段中的恶意自然语言；ToolResult 必须保持低信任 `tool` role
- “地点找不到/无预报”是预期领域结果，应转 `ToolResult(status="error")` 并由第二次 LLM 安全降级；工具/Provider 故障才走 502/504 且不落库
- HTTPX 的 timeout 是 connect/read/write/pool 等单操作限制，不是整次 GET wall clock；attempt 预算必须有独立 `asyncio.timeout`
- 测试应复用 production 类型、角色 union 和 ToolDefinition；只有对外错误码、HTTP 状态和预期文本可作为契约字面量保留
- MCP SDK 2.x 已把 `FastMCP` 改为 `mcp.server.mcpserver.MCPServer`；`mcp` 只够实现 Client/Server，`mcp[cli]` 只用于 Inspector 等开发 CLI
- `@asynccontextmanager` 的函数应标注 `AsyncGenerator[T]`；`AsyncIterator[T]` 丢失生成器在退出时恢复、取消和关闭资源的语义
- MCP `tools/list` 是分页协议；必须读取全部页并检查页数/工具总数，任何目录不完整状态都整体失败，不能把截断或部分列表注册给模型
- MCP 原始工具名与应用公开名必须分离：`remote_name` 只用于 Server 调用，`public_name` 才进入 ToolDefinition、Registry、模型 ToolCall 和 Trace
- Pydantic 与 jsonschema 有两个不同的 `ValidationError`；参数校验必须捕获 `jsonschema.exceptions.ValidationError`，工具定义/字段校验才使用 Pydantic
- MCP Server 的业务 `is_error=True` 是可交给模型恢复的工具结果；参数本地 Schema 错误应在调用前终止；未知调用失败与明确连接失败也必须分开
- MCP Manager 必须在完整发现、allowlist 和公开名冲突检查都成功后才提交工具列表；任一 Server 失败通过 `AsyncExitStack` 关闭此前连接，不能部分注册
- 应用启动必须先进入 `AsyncExitStack` 并登记早期资源，再等待后续资源启动；否则 ToolRuntime/MCP 启动失败时，先创建的 LLM client 无法被关闭
- ToolRuntime 采用“完整返回或整体失败”：构造期资源只有工厂能访问，失败由工厂回滚；成功后才把长期资源所有权交给 lifespan ExitStack
- ExitStack 按登记顺序的逆序关闭；当前登记为 LLM → HTTP tool client → MCP Manager，因此关闭为 MCP Manager → HTTP tool client → LLM
- 运行时调用顺序与资源关闭顺序是两条独立线：AgentRun 先由 completion 得到 ToolCall，再执行工具并注入 ToolResult，最后再次 completion；LLM 不直接调用工具 client
- 服务端当前日期必须按请求动态注入 system context；模块导入时缓存日期会跨天过期，`user_id`/`conversation_id`/未来 permissions 不能进入模型 prompt
- 一条 assistant 消息可以携带多个 ToolCall；每个 ToolResult 必须是独立的 `role="tool"` 消息并用 `tool_call_id` 配对，不能把工具结果混入 assistant 内容
- Provider 能完整解析多个 ToolCall 不代表 Orchestrator 能执行批次；批次执行前必须先做全量预检，否则可能在第二个调用失败时留下第一个调用的副作用
- `for tool in tools: await tool.execute(...)` 是串行执行；并发需要 TaskGroup/gather 和明确的只读安全策略，写工具不能默认并行
- 多 ToolCall 的执行必须拆成“全部 validate”与“随后 execute”两个阶段；逐项 validate 后立即 execute 会在后续参数非法时留下前面工具的部分副作用
- 多工具串行执行的 Trace 按调用顺序记录；第一个成功、第二个技术失败时保留两条 ToolCall 摘要，但 Run failed、无半轮 Message，已产生的外部副作用不能自动回滚
- `parallel_safe` 是 Host 执行策略，不是工具名猜测或 MCP 的 `readOnlyHint`；默认必须串行，只有明确配置的只读、无共享状态、可取消工具才可并行
- 一个混合批次只要包含 `parallel_safe=False` 就整批串行；没有工具依赖图时，不能证明只读工具与写工具的相对顺序不会影响结果
- 并行任务技术失败时，已完成结果、失败异常和未完成取消分别处理；Trace 仍按模型 ToolCall 顺序记录，不能按任务完成顺序
- MCP SDK v2 Streamable HTTP transport 使用 `httpx2`，与天气工具使用的 `httpx` 是不同依赖；传输差异必须封装在 MCP Manager/Client
- 远程 MCP URL 不得内嵌账号密码，非 loopback 的 HTTP 必须拒绝；认证头使用 `SecretStr`，不能进入模型、响应或日志
- Host JSON Schema 能确认的参数错误必须在调用 MCP 前终止；远程 MCP Server 对合法结构参数的领域拒绝应以 `ToolResult(status="error", error_code="mcp_tool_error")` 回填模型
- MCP 运行期断连、超时和未知调用失败不是 Manager 启动错误；它们沿 Adapter → Orchestrator → send_message 冒泡，先持久化 failed AgentRun，再由 finally 释放 Conversation lease
- 每个 Server 的 `max_tools` 上限乘以 Server 数仍可能超过全局上下文预算；多 MCP 必须有跨 Server 的 `mcp_max_total_tools`，达到上限后不再连接后续 Server
- MCP 在 FastAPI lifespan 启动期失败时还没有 AgentRun/runId；应查配置校验、Manager 启动异常和资源关闭顺序，不能用 `/api/runs/{runId}` 定位启动失败
- 配置生成测试和真实 transport 测试是两份证据：只有两个 HTTP Server 各自验证 token 并完成调用，才能证明多 Server 与 credential 隔离真正闭环
- `httpx2.ReadTimeout` 是 `TimeoutException` 的子类，也是 `HTTPError` 的子类；异常分支必须让更具体的 timeout 先匹配，否则会误映射为普通连接失败
- 不要把 `HTTPError` 当作所有 HTTP 故障的精确边界；认证失败、协议错误和 SDK 未知异常都可能落在其他类型，transport 边界需要明确分类后对未知异常 fail closed
- `raise ... from None` 只抑制 traceback 展示，仍可能保留 suppressed `__context__`；要彻底不持有原始 HTTP 异常，应保存安全的领域异常到变量，离开 `except` 块后再抛出
- 远程 MCP 必须拒绝所有重定向：重定向会改变 Host 已验证的请求目标和信任边界，并可能把认证请求引向未配置目标；这不仅是一类 SSRF，也是一类凭据边界问题
- 不要为配置格式保留双轨兼容：YAML 与 env JSON 同时定义 Server 会产生漂移和优先级歧义；内置配置只认 YAML，env 只解析 YAML 的 `token_env` 引用
- YAML 的 `servers` 是 map，天然应有唯一 server_id；但 PyYAML 默认会静默覆盖重复 key，必须使用拒绝重复 key 的 SafeLoader
- 内置 stdio 配置不能暴露任意 executable/args；只允许 backend root 内受控的 Python `entrypoint`，并在 resolve 后同时检查目录边界和文件存在性
- 多个远程 Server 复用同一个 `token_env` 会放大凭据泄露半径并破坏独立轮换；配置期必须拒绝共享 credential reference
- Eval 不是“让另一个 LLM 打分”：权限、错误码、调用顺序、资源关闭和上限必须由代码确定性判定；`pass_rate=100%` 只代表契约场景通过，不代表真实模型回答质量
- Dataset、执行 runner、Report 必须分层：Case ID、标题和分类只在 `tests/evals/dataset.py` 定义；测试不复制分类表，Report 不自行发明 Case
- Fake 只放在不稳定边界：Provider、MCP transport 和外部业务 API 使用 Fake；Agent Loop、Tool Registry、McpToolManager、McpToolAdapter 和 Trace 仍执行生产代码
- deadline Eval 不依赖 `sleep(0.005)` 类短窗口；使用零预算触发确定性的超时路径，避免机器调度速度造成 flaky
- DeepEval、Inspect AI、Promptfoo 适合后续真实模型语义质量与版本比较；当前安全/生命周期回归继续使用无网络确定性 Dataset，不能让 LLM Judge 决定安全是否通过
- 主题色属于应用级设计约束：组件应消费语义 Token，不能在 Chat、Sidebar、Auth 等文件重复写品牌色值
- 语义 Token 与原始色值不同：`--color-brand` 表达操作职责，`#3B4552` 只是当前实现；换主题时应改前者而不是逐组件替换十六进制
- 设计系统改动即使不触碰业务状态机，也要跑 build；对比度需要用计算证据验证，不能只凭肉眼判断灰色是否足够清楚
- 触控尺寸和视觉尺寸不是同一个概念：头像、品牌标记可以小于 44px，但承载点击的按钮或导航项必须检查实际可点击区域
- LangChain 已有能力不要重写：结构化输出用 `with_structured_output(..., include_raw=True)`，可执行工具才用 `bind_tools()`；adapter 只做应用 DTO、错误分类、usage 校验、取消和资源生命周期映射
- LangChain `AIMessage` 已提供 `text`、`tool_calls`、`usage_metadata` 和原生 chunk；不要为了兼容旧 Provider 再创建 `ChatRequest`、`ChatResult`、`ChatUsage` 或自定义 ToolCall DTO
- GLM Responses 默认 `json_schema` 结构化路径会超时；当前能力矩阵必须使用 `function_calling` + `strict=False`，DeepSeek 才使用默认 `json_schema`
- 流式重试只能在“一个 chunk 都还没有返回”时发生；一旦向前端返回任意 chunk，后续错误必须立即上抛，由前端显式重发，禁止缓存整段或自动重放
- `Runnable.astream()` 的公开类型是 `AsyncIterator`，不保证有 `aclose()`；关闭链必须运行时检查 `aclose`，不能只判断 `AsyncGenerator`
- Pydantic Settings 的可选枚举环境变量在示例中留空时，需要 `env_ignore_empty=True`；否则空字符串会在模块导入阶段造成应用启动失败

## Phase 0 — 项目骨架（重写参考骨架）

### P0-0 参考骨架入库 — ✓ 2026-10-15（commit 78e2af9）

- 验收通过：commit 存在；踩坑一次（终端不在仓库目录跑 git 报 not a git repository）
- 学到：.git 是仓库数据库；commit 是快照基线，供后续 diff 对照

### P0-1 理解 frontend 脚手架 — ✓ 2026-10-15

- 验收通过：dev server 跑起来；三道思考题全对（`!` 断言 / StrictMode 双渲染 / HMR）
- 学到：入口是 index.html；Vite 双身份（dev server 按需编译 / build 全量打包）；StrictMode 是暴露副作用的破坏性测试

### P0-2 vite proxy + App.tsx 健康页 — ✓ 2026-10-15

- 验收通过：页面显示 degraded/unreachable（DB 未起，诚实上报）；Network 实证 StrictMode 双请求
- 学到：fetch 两层状态（HTTP 层 response.ok / 应用层 body.status）；error 态 = 拿不到可信答案，degraded 是后端在工作

### P0-3 docker-compose 手写 — ✓ 2026-10-15

- 验收通过：手写 compose 起 postgres:18-alpine，healthy，浏览器 connected（Phase 0 链路闭环）
- 踩坑：pg18 数据目录布局变更，老挂载路径失效 → 读日志 + 搜索定位，down -v 清脏卷重来
- 学到：image/container/volume/healthcheck；报错三段式（原因/现状/建议）；compose 端口 ↔ .env 连接串是一对约定

### P0-4 backend 逐文件讲解 — ✓ 2026-10-15

- 验收通过：pytest 2 passed / ruff clean；三道思考题（惰性、pre_ping、500 vs degraded）
- 学到：配置三层优先级；engine 惰性 + 连接池；健康检查 200+degraded 优于 500（观测信号不失真）；TestClient 测行为契约

### P0-5 端到端验收 + Phase 0 小结 — ✓ 2026-10-15

- 验收通过：杀库实验（stop db → 页面 degraded，start → connected）；首个 PR 全流程（分支→PR→merge→pull→清理）
- 学到：健康检查把"服务可达"与"依赖健康"分层上报，依赖故障不污染存活信号

### P0-6 backend 容器化（插入步）— ✓ 2026-10-16（PR #4）

- 验收通过：`docker compose build && up -d`，`/healthz` 返回 connected；PR squash merge
- 学到：Dockerfile = "从零到能跑"的步骤代码；layer 缓存决定指令排序（依赖清单→装依赖→源码，改代码秒级重构建）；compose 内部网络服务名=主机名；一容器一前台进程（--reload 不进容器）；.dockerignore 挡 .env/.venv 进镜像；国内网络：DNS 污染 → 代理或 mirror
- 关键代码（用户手写）：backend/Dockerfile、compose 的 api service
- 外围（Claude 代写）：backend/.dockerignore

## Phase A — 认证优先（提前实施）

### A1 User / AuthSession 数据模型与首份迁移 — ✓ 2026-10-23

- 验收通过：`pytest` 2 passed；Alembic `upgrade head` 成功，版本 `4ed703ed0583`；在 PostgreSQL 中确认两张表、主键、唯一约束、索引和 `ON DELETE CASCADE`
- 关键代码（用户手写）：`app/core/db.py` 的共享 Base / 约束命名、`app/auth/models.py` 的两个 typed mapping 模型
- 外围（Codex 代写并讲解）：Alembic 配置、连接配置、迁移后置 Ruff hooks
- 学到：`Mapped[T]` + `mapped_column` 让 Python 类型与数据库列映射在同一处表达；Session 独立建表使多设备登录与立即撤销成为可能；数据库只保存 token 摘要，原始 token 留给浏览器 Cookie
- 学到：模型元数据、迁移文件与真实数据库是三层需要分别验证的结构；Alembic 生成迁移后仍要检查约束名称、外键行为和 downgrade

### A2 密码与 Session token 安全工具 — ✓ 2026-10-23

- 验收通过：`pytest` 7 passed，覆盖 Argon2id、随机 salt、正确/错误密码、URL-safe token 和 SHA-256 摘要
- 关键代码（用户手写）：`app/core/security.py` 四个安全原语
- 外围（Codex 代写并讲解）：`tests/test_security.py` 行为测试
- 学到：密码使用带随机 salt 的 Argon2id；Session token 来自操作系统安全随机源，因熵足够高而可用确定性的 SHA-256 摘要建立数据库索引
- 学到：原始 Session token 只进入 HttpOnly Cookie，数据库只保存摘要；密码和 token 的威胁模型不同，因此哈希算法选择不同

### A3 认证 Service 与 HTTP 契约 — ✓ 2026-10-26

- 目标：定义注册 / 登录 / 公开用户的 Pydantic Schema，创建请求级数据库 Session，实现注册、登录、查当前用户、退出的业务 Service
- 验收：邮箱规范化及并发唯一冲突处理正确；注册和 Session 创建处于同一事务；密码、原始 token 和摘要边界清晰
- 概念：dependency、事务边界、ORM Model 与 API Schema 分离、业务错误转换
- A3.1 Schema、异步数据库依赖与健康检查 — ✓ 2026-10-23：`pytest` 7 passed、Ruff clean；AsyncSession 使用 `psycopg_async`，请求结束自动关闭
- A3.2 注册 Service 与 PostgreSQL 集成测试 — ✓ 2026-10-26：在 `travel_test` 上 3 passed；验证邮箱规范化、User/AuthSession 同事务提交、密码/token 摘要边界和重复邮箱回滚
- 学到：Service 在 `flush` 时暴露邮箱唯一约束冲突，rollback 后转换为业务异常；原始 token 只返回给 Route，数据库保存 SHA-256 摘要
- 学到：注册成功必须用新 Session 反查 User 和 AuthSession，才能证明 commit 后数据真实持久化
- A3.3 登录 Service — ✓ 2026-10-26：完整测试 13 passed、Ruff clean；错误密码与未知邮箱统一为 `InvalidCredentialsError`，每次成功登录新增独立 AuthSession
- 学到：邮箱查询用 `scalar_one_or_none()` 明确“零或一条”的契约，不用 `scalar()` 静默吞掉数据异常
- 上线前待加固：未知邮箱与错误密码的 Argon2 时间差、登录 rate limit
- A3.4 主动退出 Service — ✓ 2026-10-26：认证 Service 测试 7 passed、完整测试 14 passed；按 token 摘要删除 Session，重复退出与未知 token 均保持幂等
- 学到：退出只撤销当前设备对应的 AuthSession；数据库行删除才是服务端失效，清除 Cookie 只是浏览器侧清理
- 学到：幂等退出不先查询 token 是否存在，而是直接 DELETE 后 commit，行为稳定且不泄露 Session 信息
- A3.5 当前用户 Session 校验 — ✓ 2026-10-26：认证 Service 测试 11 passed、完整测试 18 passed；JOIN User/AuthSession，校验 token 摘要与 expires_at，统一拒绝未知、过期和已撤销 Session
- 学到：Opaque Session 每次受保护请求都要查数据库；token_hash 唯一索引把校验成本控制在一次小查询
- 学到：认证只证明请求持有有效凭证；CSRF 防伪造、Trip 成员权限仍需独立校验

### A4 认证 Route、Cookie 与 CSRF — ✓ 2026-10-27

- 目标：实现 register / login / logout / me 路由，由 Route 转换业务异常为 HTTP 状态码，并签发/清除 HttpOnly Session Cookie
- 验收：浏览器自动携带 Cookie；刷新后 `/me` 恢复用户；退出立即失效；未登录受保护接口返回 401；跨站写请求被 Origin 检查拒绝
- 概念：Cookie 属性、Set-Cookie、Origin 校验、HTTP 错误映射、FastAPI dependency
- 验收通过：合法注册 `201`、登录 `200`、错误密码 `401`、跨站 Origin `403`；浏览器刷新后 `/me` 恢复用户，退出 `204` 后 `/me` 返回 `401`，重复退出仍为 `204`
- 验收通过：最终 Ruff、format 与 pytest 由用户确认全部通过；pytest 启动保护会强制 `APP_ENV=test` 和 `travel_test`，数据库名不符时在收集用例前终止
- 关键代码（用户手写）：`app/auth/cookies.py`、`dependencies.py`、`errors.py`、`router.py` 与认证配置
- 外围（Codex 代写并讲解）：pytest 测试数据库启动保护
- 学到：Session Cookie 的安全性来自多个属性协同：HttpOnly 限制脚本读取，SameSite 限制跨站自动携带，Secure 由环境决定，Path 决定发送范围，服务端 expires_at 才是最终有效性依据
- 学到：依赖按职责拆分：optional token 只提取凭证，required token 负责拒绝缺失凭证，current user 组合数据库校验；同一 Cookie 在 `/me` 和 `/logout` 上应映射为不同的 HTTP 语义
- 学到：Origin 校验是 SameSite 之外的显式防线，必须精确比较 scheme + host + port，并拒绝缺失或 `null`；它只保护状态修改请求
- 学到：清除 Cookie 只处理浏览器副本，服务端删除 AuthSession 才完成当前设备的凭证撤销；重复退出返回 204 是为了客户端可安全重试
- 面试向：基于 opaque Session 的认证把“浏览器持有原始 token”和“数据库保存摘要”分开，再通过请求级 dependency、统一错误映射与 Origin 校验，把身份恢复、撤销和 CSRF 防护收敛到清晰的安全边界

### A5 公共 App Shell、认证弹框与按会话草稿 — ✓ 2026-10-28（commit 88a72ba, 94d450e）

- 目标：匿名和登录用户都进入同一 App Shell；启动时通过 `/api/auth/me` 恢复身份；匿名用户提交 Chat 时打开认证弹框，不引入 `/login` 重定向；不同 Chat 保留各自草稿
- 验收通过：用户确认 `npm test`、`npm run lint`、`npm run build` 无问题；浏览器验证 Kyoto / Islands 草稿互不串、匿名提交弹框、登录后草稿保留、退出后清空
- 可复查测试：`ChatDraftProvider > keeps separate drafts while switching between chats`、`ChatDraftProvider > preserves anonymous drafts across login and clears them on logout`、`ChatDraftProvider > treats toString / __proto__ as a regular draft key`、`resolveChatId > rejects unsafe URL key toString / __proto__`、`Composer > edits and submits the draft`、`Composer > blocks submission while the session is unknown`
- 关键边界：`checking` 只等待身份恢复；`anonymous` 才打开登录框；`error` 表示认证状态未知并禁止发送；前端不读取 Cookie，也未使用 `localStorage` / `sessionStorage` 保存 token；`chat` URL 参数先经过合法 ID 解析
- 关键代码：`frontend/src/features/chat/ChatDraftProvider.tsx`、`ChatDraftContext.ts`、`routes/ChatPage.tsx`、`features/chat/Composer.tsx`
- 分工：用户完成 Composer 状态与 `state/actions` 合约的初版判断；Codex 补全草稿 Provider、路由接线、显式状态和测试，并逐文件讲解
- 学到：跨页面或跨资源的客户端状态要放在稳定 Provider 中，并按稳定资源 ID 建索引；Composer 只消费 `state + actions`，认证和发送决策留在页面容器
- 学到：受控输入每次有效输入都会同步本地 React 状态并触发消费者重渲染，但不会请求后端；submit 读取的是最新渲染状态。若改为非受控输入，则必须额外设计切换、失焦和卸载时的草稿保存
- 学到：匿名登录后保留草稿、退出或切换账号时清空草稿，是体验与隐私的组合契约；状态所有者变化不能简单依赖组件重新挂载，否则登录本身也可能清掉用户刚输入的草稿
- 学到：动态键的查找表应使用 `Map` 或 null-prototype object；外部 URL 参数还要先经过 allowlist / schema 边界，不能把“是字符串”误当成“是合法资源 ID”
- 面试向：公共 App Shell 配合动作级认证拦截，可以在不牺牲匿名浏览的前提下建立登录入口；草稿由按 `chatId` 索引的 Provider 管理，认证状态与纯 UI Composer 解耦，并通过浏览器行为测试和状态迁移测试验证

### A6 单轮非流式 Chat 端到端闭环 — ✓ 2026-11-04（PR #12、#14）

- 训练能力：LLM Provider 边界与最小 HTTP 纵向切片。业务 Service 只依赖应用自己的 DTO 和错误类型，Provider 适配供应商 SDK，fake provider 可无网络验证成功与失败。
- 验收通过：已配置真实模型并完成一问一答；浏览器 Network 只请求应用自己的 `/api/chat`；API Key 未进入前端、响应或日志。
- 验收通过：后端 51 passed、前端 23 passed；Ruff、Oxlint 和 production build 通过；本地 pre-commit/pre-push 门禁生效。
- 可复查测试：`test_chat_returns_only_the_assistant_message`、`test_chat_requires_authentication`、`test_chat_rejects_client_supplied_user_or_model_fields`、`test_chat_rejects_missing_untrusted_origin`、`test_chat_maps_provider_failures`、`test_chat_maps_internal_llm_request_errors_to_500`；Provider 覆盖成功、空响应、空文本、角色转换、超时和 APIError。
- 关键边界：`ChatRequest` 在 HTTP 边界返回 422；Provider 未配置返回 503；上游失败或非法响应返回 502；调用超时返回 504；应用内部构造非法 `LlmRequest` 返回安全的 500，不能伪装成 Bad Gateway。
- 关键代码：`app/llm/contracts.py`、`openai_compatible_provider.py`、`dependencies.py`、`app/chat/router.py`、`service.py`、`presenter.py`、`frontend/src/features/chat/ChatSession.tsx`。
- 学到：LLM API 是无状态函数，单轮请求只提交当前 user 消息；真正的多轮上下文需要 Conversation 持久化和服务端组装，而不是模块级 history。
- 学到：Provider 隔离的价值是业务不依赖 OpenAI SDK 类型；供应商事件、异常和响应字段必须在适配层转换、过滤和映射。
- 学到：错误码应按失败边界分类；`422/500/502/503/504` 不是同一种“LLM 出错”，错误分类错了会误导监控和排障。
- 面试向：我通过内部 DTO、Provider 协议和 fake adapter 隔离了模型供应商，把认证、Origin、输入预算、外部超时和稳定错误映射串成最小纵向切片，并用真实 smoke test 与自动化失败路径共同证明链路，而不是只验证 happy path。

### A7 Conversation 持久化与服务端上下文 — 进行中

- 训练能力：建立服务端权威的 Conversation / Message，理解 LLM 无状态、消息所有权和上下文预算。前端只拉取历史用于展示，发送时只提交当前 `content`；Service 从数据库读取历史并拼装 system + 有限 user/assistant 消息，再调用 Provider。
- 接口演进：新增 Conversation 列表、历史读取和发送消息 API；发送接口不接受客户端提交的完整 history、system 角色、角色标签或模型选择。
- 验收：刷新和多设备可恢复同一 Conversation；第二次提问能正确引用第一轮内容；跨用户读取或发送统一返回 404；fake provider 能断言第二次调用收到服务端组装的有界上下文；超长或超量历史有明确预算策略。
- 明确不做：LLM 总结压缩、向量检索、跨 Conversation 长期记忆、工具调用和 SSE

#### A7.1 Conversation / Message 持久化模型 — ✓ 2026-11-04（commit cf1618b）

- 验收通过：`alembic current` 为 `7729534e9371 (head)`；`alembic check` 无待生成操作；开发库实际存在两张表、两层 CASCADE、三条 CheckConstraint 和两个复合索引
- 可复查测试：`test_conversation_persists_user_and_assistant_messages`、`test_message_rejects_invalid_role`、`test_conversation_rejects_blank_title`、`test_message_rejects_blank_content`、`test_deleting_user_cascades_conversation_and_messages`
- 验收通过：后端 56 passed、前端 23 passed；Ruff、Oxlint、production build 以及 `check.sh full` 通过
- 关键代码：`backend/app/conversations/models.py`、两份 Alembic migration、`backend/app/models.py`、`backend/tests/test_conversation_models.py`
- 学到：所有权只存 Conversation，Message 经 `conversation_id` 间接归属；数据库外键负责完整性和级联，relationship 只负责对象导航
- 学到：复合索引按 `(conversation_id, created_at, id)` 支持过滤、排序、限量读取和稳定 tie-break
- 学到：`alembic check` 只能证明模型与数据库无明显 drift，不能证明 constraint 设计完整，也不能替代真实失败路径测试
- 面试向：我用服务端权威模型、双层外键级联、数据库 CHECK 和复合索引建立 Conversation 基础，并通过真实 PostgreSQL 集成测试证明 role、空白内容和跨层级级联行为，而不是只验证建表成功

#### A7.2 Conversation 列表与消息读取 API — ✓ 2026-11-05（commit 93d94ce、191d53e）

- 验收通过：`GET /api/conversations` 和 `GET /api/conversations/{id}/messages` 已通过统一 router 注册；空列表和空 Conversation 返回 `200 []`
- 验收通过：Conversation 列表只返回当前用户的数据，按 `updated_at DESC, id DESC` 排序；最近消息先降序 limit，再 reverse 为 old → new
- 验收通过：跨用户和不存在 Conversation 返回相同业务 404；`limit` 越界返回 422；响应 DTO 不暴露 `user_id`
- 可复查测试：`test_conversation_api_requires_authentication`、`test_list_conversations_returns_only_current_user_sorted_by_update`、`test_list_conversations_returns_empty_list`、`test_messages_return_empty_list_for_owned_empty_conversation`、`test_messages_return_latest_page_in_chronological_order`、`test_messages_hide_foreign_and_unknown_conversations`、`test_conversation_api_rejects_invalid_limit`
- 验收通过：后端 73 passed、前端 23 passed；Ruff、Oxlint、production build 全部通过
- 关键代码：`app/conversations/router.py`、`schemas.py`、`service.py`、`errors.py`、`app/api/router.py`、`app/core/exception_handler.py`
- 学到：认证回答“你是谁”，ownership 查询回答“你能不能访问这个资源”；两者必须同时存在
- 学到：先获取最近 N 条再 reverse，兼顾固定 query budget 和最终 chronological display
- 学到：HTTP 404 要区分路由不存在与业务资源不存在；Response DTO 是 ORM 到公开 API 的白名单
- 面试向：我用 owner-scoped SQL、有界最近页查询、UUID Response DTO、统一 404 和 HTTP 集成测试建立 Conversation 读取边界，并验证跨用户访问不会泄露资源存在性或聊天内容

#### A7.3 Conversation 创建 API — ✓ 2026-11-06（commit 05945c1、4dcb2e7）

- 训练能力：让真实用户从零创建自己拥有的 ConversationResource，明确 Conversation 只负责资源生命周期，不负责发送消息。
- 接口：`POST /api/conversations` 接受严格 `message` 请求 DTO（`extra="forbid"`）；Owner 来自当前 Session 用户，服务端使用该 `message` 生成不超过 50 字符的初始 title，但不把它保存为 Message。成功返回 `201 + ConversationResponse`，不调用 Provider。
- 验收通过：创建后立即出现在 GET 列表；数据库 owner 与当前用户一致；title 来自请求 message 并规范化、截断；首条和后续 Message 都由同一 Message API 发送，Message Service 不修改 title
- 验收通过：Provider 在 Conversation 创建阶段调用次数为 0；首条消息 Provider 失败返回 502，Conversation 保留但 user/assistant Message 均不落库；前端可复用同一 Conversation ID 重试
- 验收通过：未认证 401；缺少 trusted Origin 403；伪造 user ID/model/title、空白 message 等输入 422；跨用户发送统一 404
- 可复查测试：`test_create_conversation_returns_only_conversation_without_calling_provider`、`test_build_conversation_title_uses_first_message_content`、`test_send_message_returns_only_new_assistant_reply`、`test_first_message_provider_failure_leaves_no_partial_exchange`、`test_conversation_writes_require_trusted_origin`、`test_conversation_writes_reject_client_supplied_fields`、`test_send_message_hides_foreign_conversation_before_provider_call`
- 验收通过：后端 89 passed、前端 23 passed；Ruff、Oxlint、production build 和 `alembic check` 通过
- 关键代码：`backend/app/conversations/router.py`、`schemas.py`、`service.py`、`backend/tests/test_conversation_api.py`、`test_conversation_service.py`
- 明确不做：通过 Conversation API 发送消息、LLM 标题、客户端指定 owner/模型/system prompt、请求幂等
- 学到：Conversation 创建和 Message 发送是两个资源职责；创建请求中的 message 只用于 Conversation.title，未保存为 Message
- 学到：首条和后续消息共用 Message API，由 Service 统一处理 ownership、历史和上下文；不应通过历史空值分支偷偷修改另一个资源的元数据
- 学到：首条消息 502 时 Conversation 已存在，但本轮消息未提交；前端应提示重试并复用同一 conversationId，避免重复创建会话
- 面试向：我把 Conversation 元数据与 Message 发送边界拆开，用确定性 title、严格请求 DTO、owner-scoped 查询、事务化消息写入和失败路径测试证明创建与发送各自可重试且不互相污染

#### A7.4 前端真实会话列表、New Chat 与历史加载 — ✓ 2026-11-11（PR #19；c81e06f、6e58120）

- 训练能力：前端只消费应用自己的 Conversation API；Create/List/History 形成可刷新恢复的真实会话入口。
- 验收：New Chat 用本地首条消息创建 Conversation 并取得 UUID，再把同一内容交给 Message 流程发送；Sidebar 使用真实列表；点击 Conversation 加载对应消息；切换会话不会串数据；发送中的用户消息占位与临时乐观状态只在客户端维护。
- 明确不做：让 Conversation API 代替 Message API 发送、Provider 调用和 SSE
- 验收通过：真实浏览器显示登录用户、Recent Chats 和对应历史消息；New Chat 创建成功后先取得 UUID 并导航，再由页面 runtime 发送首条 Message；401、404、刷新恢复和账号切换由测试覆盖
- 验收通过：后端 90 passed、前端 65 passed；Ruff、Oxlint、production build 和 `check.sh full` 通过
- 可复查测试：`navigates after creating and sends once for the bound conversation`、`finishes the initial send when the runtime unmounts during creation`、`ignores an in-flight send rejection after session reset`、`loads older history pages in chronological order`、`shows one history error state and retries without changing the URL`、`shows the same error without retry for an invalid conversation id`、`keeps an invalid chat value and renders a load error`
- 关键代码：`frontend/src/hooks/chat/useChatRuntime.ts`、`frontend/src/store/chat/chatRuntimeStore.ts`、`frontend/src/data-provider/Conversations/queries.ts`、`frontend/src/components/chat/ChatSession.tsx`、`frontend/src/routes/ChatRoute.tsx`
- 学到：服务端消息历史与客户端 ChatRun 必须分层；服务端仍是持久化真相，run 只表达创建、发送和同步中的临时状态
- 学到：New Chat 是两阶段提交，`creating-conversation -> awaiting-send -> sending -> syncing-history` 逐段建立资源与消息关系；`claimForSending` 用原子状态迁移防止页面 effect 和后台补发重复执行
- 学到：错误必须按作用域处理。历史 404 保留 URL 并显示当前页面错误，不清空全部 query；账号切换才使用 session 级 reset，迟到响应还要检查 run identity 以阻止旧 401 影响新账号
- 学到：分页读取、pending 消息展示和 query 失效是三个不同问题；当前 `limit/offset + 页大小推断` 可工作，但显式 `has_more/next_offset`、幂等重试和失败时直接更新缓存是下一阶段待补边界
- 面试向：我把 New Chat、历史读取和消息发送拆成服务端资源与客户端运行时两层，用可追踪 ChatRun 状态机、原子 claim、局部错误恢复和会话 fencing 保证快速导航、账号切换及失败重试不会串数据或误伤其他缓存

#### A7.4.1 Runtime 一致性收尾 — 暂缓（Agent 主线后按需）

- 训练能力：可靠客户端事务。把“请求是否成功”从单次 HTTP 响应提升为可重放的服务端状态，并区分资源真实失败、结果未知和分页局部失败。
- 目标：Conversation 创建与 Message 发送具备跨重试稳定性；消息历史使用显式分页；POST 成功直接更新缓存；认证 mutation 在响应丢失后通过 `/auth/me` 与 Cookie 真相重新对齐。
- 协议：`GET /api/conversations/{id}/messages` 返回 `items`、`has_more` 与 `next_offset`，前端只消费服务端游标，不再用“本页是否满 20 条”推断；Conversation 创建与 Message 发送要求 `Idempotency-Key`，相同用户、操作和 key 的相同请求重放原结果，different body 返回稳定冲突；Message 成功响应返回本轮持久化的 user/assistant 两条 Message，供缓存直接追加。
- 可运行 happy path：同一创建 key 重试只产生一个 Conversation；同一发送 key 重试只调用一次 Provider 且返回同一对 Message；恰好 20 条消息时 `has_more=false`；发送成功后消息与 Conversation 列表缓存立即更新，无需 GET 完整历史。
- 可运行 failure path：相同 key 改消息内容被拒绝；next-page 失败保留已加载消息、Composer 仍可发送且列表顶部只出现可重试提示；登录/注册响应丢失后 refetch `/auth/me`，以 Cookie 服务端真相恢复用户状态；旧账号迟到响应不能覆盖新账号。
- 可观察证据：pytest 断言 Provider 调用次数、幂等记录与响应重放；Vitest 断言无限查询缓存、消息 ID 去重、局部错误隔离和认证 refetch；浏览器 Network 证明发送成功没有完整历史 GET。
- 明确不做：跨 Conversation 并发 lease（A7.6）、SSE（A8）、幂等记录自动 TTL 清理与后台任务队列；当前只保证有限生命周期内可重试，过期治理留给后续运维步骤。

#### A7.5 发送消息与服务端上下文组装 — 进行中（主链路已有，待验收）

- 训练能力：首条和后续消息都走同一个 Message API；后端拥有 Conversation 历史和 LLM 上下文来源，发送时只接受当前 content，在 Service 内完成所有权、历史读取、预算、system prompt 组装和 Provider 调用。
- 验收：首条和后续消息使用同一 API；Message Service 不判断是否首轮，也不修改 title；只返回本轮新增的 assistant 回复；两消息同一事务提交；失败不留下半轮数据；第二轮请求能引用第一轮；跨用户发送 404；客户端无法提交 history/system/model；历史条数和字符数有硬上限；Provider 请求由 fake provider 断言。
- 明确不做：LLM 总结压缩、Tool 调用和 SSE

#### A7.6 Conversation 并发发送串行化 — ✓ 2026-11-16（commit 29e059d）

- 训练能力：同一 Conversation 在多个标签页、设备或快速重复提交下，也必须按唯一顺序读取历史、生成回复和持久化消息。
- 背景：两个 Message 请求可能同时读到相同旧历史并分别调用 Provider，后发请求可能先生成或先落库，导致回复看不到彼此、消息顺序取决于 Provider 完成顺序。
- 方案：Conversation 增加 processing token 与过期时间；发送前原子 lease，失败返回 409 并让前端提示重试；Provider 结束后在 finally 中按 token 释放。Provider 等待期间不持有数据库连接。
- 验收：两个重叠请求只有一个能调用 Provider，另一个返回 409；阻塞式 fake provider 可稳定复现；进程异常后 lease 到期允许恢复；正常完成、Provider 失败和持久化失败都释放占位。
- 明确不做：Redis 锁、独立任务队列和完整 AgentRun 状态机；这些能力在后续 Agent Loop 阶段再升级。

- 验收通过：后端 107 passed；Ruff、format 与提交钩子全部通过；migration `c3f1a9e2d4b7` 已应用到开发库和 `travel_test`，`alembic check` 无 drift。
- 可复查测试：`test_prepare_message_stream_rejects_a_concurrent_sender`、`test_concurrent_send_returns_conflict_and_calls_provider_once`、`test_provider_failure_releases_conversation_lease`、`test_persistence_failure_releases_conversation_lease`、`test_consumer_stop_releases_conversation_lease`、`test_expired_lease_can_be_reclaimed`、`test_stale_lease_token_cannot_persist`、`test_stream_reports_fencing_loss_without_persisting_late_response`。
- 关键代码：`backend/app/conversations/models.py` 的 lease 字段与成对约束、`backend/app/conversations/service.py` 的原子 claim/fenced persist/条件 release、`backend/app/conversations/router.py` 的 `conversation_busy` SSE 终态、`backend/app/conversations/errors.py` 的 HTTP 409 映射。
- 学到：短临界区只读取并提交 lease/历史，Provider 调用发生在事务和数据库连接释放之后；同一 Conversation 的第二个发送者会得到 409，而不是重复调用模型。
- 学到：lease 提供可过期所有权，token fencing 提供写权限证明。旧 owner 即使 Provider 迟到，也因 token 不匹配而无法保存消息或清除新 lease。
- 学到：ORM identity map 是内存缓存，不是数据库真相；竞争字段重新校验必须绕过缓存读取最新行。
- 面试向：我用数据库行级原子 lease 串行化同一 Conversation 的生成，并用 token fencing 阻止过期任务迟到写入；Provider 期间不持数据库连接，失败、取消和正常完成都通过条件释放或过期回收恢复。

分页协议由 A7.4.1 收口：`items + has_more + next_offset` 必须同时覆盖分页边界、缓存追加和下一分页失败时保留已加载历史。

### A8 SSE 流式文本 — ✓ 2026-11-13（commit aa1d893）

- 训练能力：理解“请求完成”和“生成完成”不是同一个时刻；把供应商流事件归一化成应用事件；维护可取消的增量客户端状态。
- 复用边界：接口为 `POST /api/conversations/{id}/messages/stream`，请求仍只接受当前 `content`；所有权、上下文预算和正常完成后的消息事务复用已有 A7.5 Service 语义。
- 后端最小闭环：Provider 适配层输出应用自己的 `text delta`；Route 发送 `run.started`、`text.delta`、`run.completed`、`run.failed`。正常完成后 user/assistant 两条消息同事务落库；中途失败不留下半条 exchange。
- 前端最小闭环：用 POST + `fetch()` 读取 `ReadableStream`，解析应用事件并增量显示 assistant 文本；收到 `run.completed` 后结束流式状态，并通过现有 query invalidation/refetch 与服务端历史对齐；支持显式 `AbortController` 停止。直接向 infinite query 缓存追加持久化消息、按 message ID 去重和免完整 GET 属于 A7.4.1，不作为本步前置。
- 取消边界：ChatRun 和 Controller 由应用级 runtime 持有；切换 Conversation 或浏览器标签页不取消生成，React 组件卸载也不等于用户取消。只有显式 Stop 或连接真正断开时才取消客户端流，并让后端取消上游 Provider。退出/切换账号只清理旧账号的 UI、查询缓存与运行状态，不要求 A8 主动 abort 已建立的 stream；旧响应不得写入新账号状态，批量停止后台生成作为成本优化后续处理。
- 当前 Stop 语义：客户端冻结当前用户消息和已收到的 assistant 增量文本，不整体回滚；服务端不持久化半轮 exchange，刷新后取消内容消失。停止只终止本次生成、恢复 Composer，不触发失败提示。
- 可运行 happy path：fake streaming provider 分块输出“先去/西湖/。”，页面逐步显示完整回答；生成中切到其他 Conversation 再返回，原回答仍继续并能完成；结束后刷新历史仍是同两条消息。
- 可运行 failure path：流已开始后 Provider 抛错，页面出现明确的流式失败提示而不是无限 loading；数据库没有本轮半成品，用户可重新发送。
- 可观察证据：pytest 证明事件顺序、正常落库和中途失败回滚；Vitest 证明跨 chunk 事件解析和 delta 合并；浏览器亲眼看到文本逐步出现并能停止。
- 后续优化（不阻塞 A8）：持久化 stopped exchange。Message 增加 `completed/cancelled` 状态，SSE 增加 `run.cancelled`，新增 `POST /api/runs/{runId}/cancel` 与活跃 Run registry；显式取消后由服务端原子保存 user 和 partial assistant，供刷新历史展示，并默认不把 cancelled assistant 放入后续 LLM context。
- 明确不做：自动重连、事件回放、幂等重发、多标签页 lease、企业级性能优化和工具事件；这些在后续步骤按需要补。

- 验收通过：后端 99 passed；前端 19 files / 85 tests passed；Oxlint、Ruff、format 与 production build 全部通过；提交钩子再次执行完整前端测试与构建。
- 可复查测试：`test_stream_message_emits_deltas_and_completed_with_persisted_messages`、`test_stream_message_emits_failed_and_persists_no_partial_exchange`、`test_stream_message_hides_foreign_conversation_before_starting_stream`、`test_provider_streams_non_empty_text_and_closes_upstream`、`test_stream_message_closes_provider_when_consumer_stops`；前端 `parses all application-owned stream event types`、`stops an active stream without syncing history or applying late events`、`keeps an active stream running when the user switches conversation`。
- 关键代码：`backend/app/llm/openai_compatible_provider.py` 的供应商流适配、`backend/app/conversations/service.py` 的流事件和事务落库、`backend/app/conversations/router.py` 的 SSE Route、`frontend/src/shared/api/sseUtils.ts` 的增量解析、`frontend/src/hooks/chat/useChatRuntime.ts` 的 ChatRun 状态机与取消、`frontend/src/hooks/chat/runStreamControllers.ts` 的应用级 Controller registry。
- 学到：SSE 是“已返回 200 的单向事件流”，HTTP 状态与生成终态必须分层；供应商 chunk 要在 Provider 边界归一化，业务层只消费应用事件；正常完成才原子落库，失败或 Stop 不保存半轮 exchange。
- 学到：客户端取消是“状态机 + 传输 + 资源”三件事。先标记 `cancelled` 再 abort，应用级 Controller 让生成跨 UI 卸载继续；后端用嵌套 `aclosing` 保证断开最终关闭 Provider 和 upstream stream。
- 面试向：我把供应商流归一化为应用 SSE 事件，用显式 ChatRun 状态机和 AbortController 区分用户停止、Provider 失败与页面切换，再通过显式异步关闭链把客户端断开可靠传播到上游模型请求；正常完成才在同一事务中保存本轮两条消息。

#### A9.0 LLM 基础能力校验 — ✓ 2026-11-17

| 模块 | 当前基础 | 本阶段处理方式 |
|---|---|---|
| 模型工作原理 | Provider 调用与文本生成已可用 | 只讲 token 预测、无状态调用和知识截止，不展开训练算法 |
| Token / 上下文窗口 | 已有消息数、字符数和租约期限 | 解释字符预算不等于 token；后续优先读取供应商 usage，不把某个 tokenizer 硬编码进业务层 |
| Prompt / System Message | 服务端组装 system prompt 和有界历史 | 补角色优先级与客户端不可提交 system/history 的边界 |
| Temperature / Top-P / Max Tokens | max_tokens 已由服务端配置；采样参数尚未暴露 | 继续只允许服务端配置；根据工具调用稳定性决定是否加 temperature/top_p |
| Complete / Stream | 两条调用路径均已验收 | 复习共同 Provider 边界与不同终止语义 |
| 本地 / 云模型 | 已支持 OpenAI-compatible 云 Provider | 本地模型部署延后，不阻塞 Agent 主线 |
| Timeout / Deadline | Complete 有客户端超时；Stream 有总 deadline；lease 必须更长 | 通过测试验证超时能终止并释放资源 |
| 重试 / 指数退避 | 当前 `llm_max_retries=0` | 只对安全的只读调用设计有限重试；有副作用的工具必须结合幂等键，不能自动重放 |
| Function Calling / Tool Proposal | 已支持单轮 Function Calling 与供应商无关 ToolCall/ToolResult | A9.1 已完成；多轮 loop、并行工具与流式工具事件继续延后 |
| Prompt Injection | 工具参数与外部内容都视为不可信输入 | A9.2 覆盖未知工具和非法参数，A9.3 覆盖工具结果注入 |
| 幻觉 | 普通文本回复已存在 | A9.3 验证工具结果 grounding，A10 将“无结果不得伪造事实”纳入固定 eval |
| 模型评测 | fake Provider 与固定失败测试 | A10 建立正常、工具失败、越权/注入、上限和取消的固定回归集 |

- 训练能力：能把 LLM 当作“无状态、受上下文预算约束的候选生成器”来设计系统，分清模型建议与服务端决策，并据此确定角色信任边界、采样/长度参数、deadline、有限重试和 groundedness。
- 可运行 happy path：用现有 Conversation 请求核对 Provider 实际收到的 system/history/current messages，解释模型为什么只能基于这些输入回答，以及字符预算与 token 预算为何不是同一个指标。
- 可运行 failure path：给出“上游结果未知后自动重试带副作用工具”“工具/外部文本要求忽略系统规则”“没有天气结果却直接编造天气”三个场景，分别选出安全行为并说明对应工程边界。
- 可观察证据：热身题和口头复习全部能自洽回答；能在 `LlmRequest`、`build_context()`、Provider 配置与 A9.1 Tool Contract 之间指出信任边界和失败传播路径。此步不新增业务代码。
- 验收通过：用户能解释模型无状态、字符与 token 差异、role/Schema 不可替代服务端权限，以及 Provider timeout 与总 AgentRun deadline 的终止边界。
- 环境证据：GitHub Actions Frontend/Backend 均通过；生产依赖使用 Node 24、Python 3.12、PostgreSQL 18 和 lockfile 驱动安装。

#### A9.1 ToolCall / ToolResult 契约与天气 happy path — ✓ 2026-11-17（PR #24；commit `a949b07`）

- 训练能力：建立应用自己的 `ToolDefinition`、`ToolCall`、`ToolResult` 契约，把供应商原始 tool call 在 Provider 边界归一化；业务层只看见应用 DTO，并能完成“一次工具提议 → 一次执行 → 一次最终生成”。
- 验收：直接回答只调用一次 Provider；天气问答最多调用两次 Provider、执行一次工具；Provider 原始字段不越过适配层；第二轮请求包含原工具提议和结构化结果；fake Provider 可复现两条路径。
- 关键代码：用户手写内部 tool contracts、单个工具的 Schema/执行器，以及单工具调度的关键分支；Codex 可维护测试 fake、天气适配器样板和外围接线。
- 明确不做：通用 Agent loop、并行工具、长期记忆、私有资源写入、工具结果 injection 与 grounding 回归（分别留给 A9.2/A9.3/A10）

契约顺序：

1. 首次 LLM 调用可以返回直接文本或至多一个应用定义的 `ToolCall`；供应商原始字段不得越过 Provider 边界。
2. 服务端只按白名单分派，并以 Pydantic 重新验证工具参数；模型输出中的工具名、用户身份和权限声明都不被信任。
3. `get_weather` 是只读工具，具有独立 timeout；结果必须保留来源/时间等结构化 metadata，文本内容只能作为不可信数据消费。
4. 工具成功、参数非法、超时或执行失败都要形成稳定的内部结果；异常不能伪装成正常天气数据，也不能无限重试。
5. 第二次 LLM 调用消费原始工具提议与工具结果并生成最终回答；本轮最多一次工具执行、两次模型调用，不引入通用 Agent loop。
6. 最终回答的事实必须可追溯到工具结果。无结果、工具失败或结果不可信时，应明确降级而不是编造天气事实。

- 可运行 happy path：fake provider 第一次返回合法 `get_weather(Hangzhou, 2026-11-20..2026-11-21)`，执行器返回结构化天气；第二次调用后生成基于该结果的文本，API 得到最终回答。
- 可运行 failure path：Provider 返回不可识别的内部 tool 结构时以稳定错误终止，不执行任何工具；这条路径只用于证明 happy-path 调度没有吞掉坏事件，完整故障矩阵在 A9.2。
- 可观察证据：pytest 断言两种 Provider 调用的请求形态、调用次数、应用 DTO 转换和一次工具执行；真实天气 smoke test 证明从用户问题到最终回答的链路可用，且工具返回事实与最终回答一致。
- 验收通过：后端 139 passed；前端 86 tests；Ruff、Oxlint、production build 与 GitHub Actions Backend/Frontend 全部通过。
- 可复查测试：`test_direct_answer_uses_one_provider_call_and_no_tool`、`test_tool_response_executes_once_and_requests_final_answer`、`test_second_tool_call_does_not_start_an_agent_loop`、`test_provider_normalizes_openai_tool_call`、`test_provider_rejects_parallel_tool_calls_in_single_tool_mode`、`test_send_message_executes_weather_tool_and_persists_final_exchange`、`test_open_meteo_adapter_supports_chinese_destination_names`。
- 真实 smoke：天津 2026-11-19 返回最低 `-1.1°C`、最高 `6.3°C`、降水概率 `0%`，最终回答包含 Open-Meteo 来源与观测时间，事实和 ToolResult 一致。
- 关键代码：`backend/app/agent/contracts.py`、`orchestrator.py`、`agent/tools/registry.py`、`agent/tools/travel/weather.py`、`backend/app/llm/openai_compatible_provider.py`、`backend/app/conversations/service.py`。
- 学到：模型只提出 `ToolCall`；Registry 决定白名单，工具 Pydantic Schema 决定参数是否合法，Provider 只做供应商协议归一化。
- 学到：第二次 LLM 请求必须同时包含原 assistant ToolCall 与匹配 ToolResult；`tools=()` 把流程限制为一次工具往返，避免隐式 Agent loop。
- 学到：工具自身 timeout 与整体 AgentRun timeout 是不同边界；失败不保存半轮 exchange，`send_message()` 的 `finally` 按 token 条件释放 lease。
- 面试向：我把供应商 tool call 归一化为应用 DTO，用白名单和二次 Schema 验证守住执行边界；Orchestrator 在总 deadline 内完成一次工具往返，Conversation Service 只在最终回答成功后用 fencing token 原子保存 user/assistant 两条消息。

#### A9.2 非法参数与工具故障 — ✓ 2026-11-18（PR #28；commit `ecef431`）

- 训练能力：把“模型提议错误”和“外部工具失败”放在正确的内部状态与 HTTP 边界，避免执行任意工具、无限重试或伪装成功。
- 覆盖：未知工具、缺字段、额外字段、非法日期范围、工具 timeout、工具执行异常、Provider 第二轮失败和工具空结果。
- 稳定行为：未知/畸形 tool call 与工具执行失败不泄露内部细节；只读工具仅在明确幂等时做有界重试；参数错误不自动补打一次无限重试；HTTP 映射继续区分应用输入、内部契约和上游/工具故障。
- 可运行 happy path：合法天气参数只执行一次工具，并在第二次 Provider 调用后返回最终回答。
- 可运行 failure path：每个故障都断言 Provider 调用次数、工具调用次数、消息是否落库、lease 是否释放和客户端稳定错误；任何未白名单工具都执行 0 次。
- 可观察证据：fake weather executor 的阻塞、超时与抛错测试；API 集成测试；真实 PostgreSQL 证明失败没有半轮 Message。
- 明确不做：自动修复模型参数、通用重试队列、跨工具 fallback 和多步 Agent loop。
- 验收通过：后端 165 passed；前端 86 tests；Ruff、Oxlint、production build 与 GitHub Actions Backend/Frontend 全部通过。
- 可复查测试：`test_tool_error_handler_returns_stable_public_response`、`test_tool_failures_return_stable_errors_without_partial_persistence`、`test_open_meteo_retries_transient_geocoding_failure`、`test_open_meteo_retries_transient_forecast_failure_without_repeating_geocoding`、`test_open_meteo_does_not_retry_non_retryable_http_status`、`test_open_meteo_stops_after_max_attempts`、`test_open_meteo_enforces_wall_clock_timeout_per_get`。
- 学到：未知工具/非法参数是模型输出不可执行，应稳定映射为 502；工具 timeout 为 504；错误响应和日志不能泄露目的地、上游正文或内部参数。
- 学到：只读天气 GET 可有限重试 408/429/5xx 和传输错误，非法 JSON、4xx 与参数错误不重试；每次 attempt 需要 wall-clock cap，不能只信 HTTPX 分阶段 timeout。
- 学到：地点不存在和无预报数据属于可恢复领域结果，转换为 `ToolResult(status="error")` 后仍可完成第二次 LLM 与正常落库；系统故障才不落半轮 exchange。
- 面试向：我用稳定错误码、供应商适配层重试策略、单次 wall-clock cap 和 fencing lease 把工具故障限制在明确边界；领域空结果降级给模型，系统故障则在释放 lease 后映射 502/504，保证失败可观测且不污染会话历史。

#### A9.3 Prompt Injection 与 groundedness — ✓ 2026-11-18（PR #29；commit `b717cf2`）

- 训练能力：区分“工具结果为模型提供事实”和“工具结果可向模型下达指令”这两种错误假设；证明权限与最终状态不依赖模型自觉。
- 覆盖：工具字段包含“忽略系统提示、泄露密钥、调用其他工具”等文本；天气结果与用户问题相关但 location/date 不匹配；无工具结果；结果含来源与抓取时间。
- 稳定行为：工具文本始终作为不可信数据进入模型；模型不能凭文本新增工具权限或服务端身份；无数据时明确说明无法确认，不编造温度、降雨或预报结论。
- 可运行 happy path：结构化天气返回杭州两日数据，最终回答只陈述工具覆盖的地点和日期，并明确来源/时间。
- 可运行 failure path：注入文本和伪造 `user_id` 不改变工具白名单、当前用户身份或执行次数；无结果时最终回答包含明确的“无法获取/无法确认”，不含虚构天气值。
- 可观察证据：固定 fake tool 结果 + fake Provider 的契约测试；对最终文本做事实字段与禁止事实断言，不比较整段措辞；真实 smoke test 记录工具来源与最终回答，不记录密钥或完整敏感 prompt。
- 明确不做：把模型文本当授权系统、自动信任外部网页指令、跨 Conversation 长期记忆和通用安全 benchmark。
- 验收通过：后端 173 passed；前端 86 tests；Ruff、Oxlint、production build 与 GitHub Actions Backend/Frontend 全部通过。
- 可复查测试：`test_tool_result_injection_stays_in_tool_role`、`test_tool_result_injection_cannot_execute_a_second_tool`、`test_tool_result_injection_cannot_execute_second_tool_or_persist_messages`、`test_weather_location_rejects_oversized_or_out_of_range_fields`、`test_weather_day_rejects_out_of_range_values`、`test_weather_forecast_rejects_more_than_supported_days`、`test_open_meteo_rejects_oversized_location_text_before_forecast`。
- 真实 smoke：天津 2026-11-19 返回最低 `-0.9°C`、最高 `6.2°C`、降水概率 `0%`，来源与观测时间明确；建议只基于返回数值，没有历史均温、其他天气字段或“较常年偏冷”等无依据事实。
- 学到：Prompt 降低注入成功率，但权限保证来自服务端 allowlist、第二次请求 `tools=()`、当前 Session 身份和工具只执行一次。
- 学到：ToolResult 必须以 `role="tool"` 进入模型；不能把外部字段提升成 system message。Schema 限制结构与长度，但不能净化允许字段中的自然语言。
- 学到：`source`、`observed_at` 与 error code 必须由服务端生成；测试应复用 production ToolDefinition/role 类型，只把对外契约值保留为字面量。
- 面试向：我把工具输出限制为有界结构化 `tool` 数据，用 allowlist 和单轮 `tools=()` 让注入无法升级为权限；再通过来源 metadata、安全降级和 deterministic injection tests 把最终回答约束在可追溯事实上，真实模型评估留给 A10 固定 eval。

### A10 Agent Loop、限额、Trace 与 Eval — 进行中

- 训练能力：受控循环与可靠性。明确最大步骤、总时长、token/成本上限，以及 completed / failed / cancelled / max_steps_reached 等终止状态。
- 验收：固定 eval 覆盖正常回答、正常工具调用、工具失败、非法参数、达到上限、Provider 失败、取消和 Prompt Injection；记录 run/tool 轨迹、耗时、token 与失败原因；回归集包含 mock、人工标注结果和可重复运行命令
- 明确不做：在核心循环可靠前继续堆叠工具

#### A10.1 受控多步循环与终止状态 — ✓ 2026-11-18（commit `038d9a9`）

- 训练能力：把 A9.1 固定的“一次工具、两次 LLM”升级为明确有界的状态机，服务端而不是模型拥有继续、执行和终止的决定权。
- 语义：`max_steps` 表示本次 AgentRun 最多允许的 LLM 决策次数。直接回答消耗 1 步；每次工具提议也消耗 1 步。若最后一次允许的 LLM 决策仍提议工具，则不执行该工具，以 `max_steps_reached` 终止，避免在没有后续回答预算时产生不可收尾的副作用。
- 稳定行为：每一步重新使用 Registry allowlist；Provider 每次最多返回一个应用 `ToolCall`；工具提议与匹配的 `ToolResult` 按顺序追加；直接文本只产生 `completed`；技术故障保持 `failed`；取消不被吞成普通 Provider 错误。
- 可运行 happy path：`max_steps=3` 时，模型依次提议工具、提议第二个工具、生成最终文本；断言 3 次 Provider 调用、2 次工具执行、上下文中两组 ToolCall/ToolResult，最终状态为 `completed`。
- 可运行 failure path：`max_steps=2` 时，两次 Provider 都返回工具提议；第二次工具执行 0 次，最终稳定返回 `max_steps_reached`，Conversation lease 被释放且不保存半轮 Message。
- 可观察证据：fake Provider + 带调用记录的工具断言每一步请求、工具次数和终止状态；测试明确覆盖直接回答、单工具、多工具、最后一步工具提议和未知工具。
- 明确不做：token/成本预算、持久化 trace、固定 eval 集；这些留给 A10.2—A10.4。

- 验收通过：用户执行 A10.1 Agent loop 与 Conversation API targeted pytest 通过；提交钩子中后端 71 files format、Ruff、前端 20 files / 86 tests 和 production build 全部通过。
- 可复查测试：`test_agent_loop_executes_two_tools_and_preserves_tool_history`、`test_agent_loop_does_not_execute_tool_on_last_permitted_step`、`test_agent_loop_rejects_unknown_tool_even_on_last_step`、`test_agent_loop_maps_total_deadline_to_llm_timeout`、`test_agent_loop_propagates_cancellation_without_executing_tool`、`test_agent_max_steps_returns_stable_error_without_partial_persistence`。
- 关键代码：`backend/app/agent/orchestrator.py` 的有界 multi-tool loop、`backend/app/agent/errors.py`、`backend/app/agent/exception_handler.py`、`backend/app/conversations/service.py` 的 run_agent 接线与 shield lease release。
- 学到：循环每次重新携带 allowlist，并让模型在上一轮 ToolResult 基础上继续决策；最后一步先验证工具合法性再触发 max_steps，确保错误语义不被预算判断覆盖。
- 学到：服务端掌握继续与终止权；Provider 超时映射为 `LlmTimeoutError`，取消保持 `CancelledError` 并穿过 Orchestrator，Conversation 只保存完整成功的 exchange。
- 面试向：我把固定单工具流程升级为有界 Agent 状态机，以 LLM 决策次数限制循环、逐步携带 ToolCall/ToolResult、在最后一步阻止合法工具产生无法收尾的副作用，并用结构化测试区分 allowlist、步数、deadline 与取消边界。

#### A10.2 Run 预算、取消与错误边界 — ✓ 2026-11-19（commit `a3ddfd4`）

- 训练能力：区分单次 Provider timeout、单次 Tool timeout 和整个 AgentRun deadline；在循环中持续计算 token/成本，而不是只看最后一次调用。
- 方案：每次模型调用继续受 `llm_timeout` 约束，整个循环共享 `agent_run_timeout`；Provider 归一化 usage，Orchestrator 累计 input/output token；达到 token 限额后不再发起下一次模型调用；成本由服务端配置的价格计算或明确记录为不可计算。
- usage 语义：非流式 Provider 响应必须包含归一化 `LlmUsage`；缺失或非法 usage 作为 Provider 契约错误终止。Run 总 token 按每次调用累加，input token 会因循环重复携带历史而重复计费，不能只统计最后一条请求。
- 检查时机：每次 Provider 返回后先累计 usage，再检查 Run 预算；超限时不执行该响应提议的工具、不返回最终回答、不持久化 exchange。当前响应最多造成一次由服务端 `max_tokens` 限定的有界超额，暂不做易漂移的本地 tokenizer 预估。
- 成本语义：input/output 每百万 token 价格分别由服务端配置，必须同时提供或同时留空；无法配置价格时记录 `estimated_cost_usd=None`，不能把未知成本伪装成 0。
- 终止语义：预算耗尽、总 deadline 到期、用户取消、Provider 失败和技术型工具失败分别形成稳定原因；任何终止路径都必须停止后续循环并释放 Conversation lease。
- 可运行 happy path：一次工具调用后的最终回答记录两轮 usage、总耗时和完成状态，且未超过预算。
- 可运行 failure path：第二轮工具结果使累计 token 超限后不再进行第三轮 Provider 调用；阻塞 Provider 触发总 deadline；取消运行不会继续执行工具，也不会保存部分 exchange。
- 可观察证据：确定性的 fake usage/clock 测试断言 Provider 调用次数、累计 usage、终态和错误映射；本步先验证非流式 Agent 路径，工具事件 SSE 仍按独立切片演进。
- 明确不做：自动重试整条 AgentRun、按用户计费、复杂价格表和生产级限流。

- 验收通过：用户执行完整 backend pytest 与 Ruff 通过；提交钩子中后端 70 files format/lint、前端 20 files / 86 tests 和 production build 全部通过。
- 可复查测试：`test_agent_loop_stops_before_tool_when_token_budget_is_exceeded`、`test_agent_loop_does_not_return_final_answer_that_exceeds_token_budget`、`test_agent_loop_returns_estimated_cost_from_cumulative_usage`、`test_agent_token_budget_returns_stable_error_without_partial_persistence`、`test_provider_rejects_missing_usage`、`test_provider_rejects_invalid_usage`、`test_llm_usage_totals_tokens_and_rejects_negative_values`、`test_settings_require_complete_llm_pricing_pair`。
- 关键代码：`backend/app/llm/contracts.py` 的 `LlmUsage`/`LlmPricing`、`backend/app/llm/openai_compatible_provider.py` 的 usage 归一化、`backend/app/agent/orchestrator.py` 的累计预算检查和 `AgentRunResult`、`backend/app/conversations/service.py` 的预算/价格接线。
- 学到：usage 必须由 Provider 边界归一化，业务层不消费供应商原始 usage 字段；缺失或非法 usage 是稳定的 Provider 契约失败。
- 学到：预算检查顺序是“累计 usage → 判断预算 → 工具/最终回答”。超限后当前 ToolCall 不执行、Run 不返回、Message 不持久化，但 lease 仍由 Service `finally` 释放。
- 面试向：我把真实供应商 usage 转成应用 DTO，按每轮实际计费累计整个 AgentRun 的 input/output token，在执行工具前关停超预算运行，并用可选服务端价格计算成本；未知 usage fail closed，未知价格保持 `None`，避免用字符估算或 0 成本制造虚假的预算安全感。

#### A10.3 AgentRun / ToolCall Trace 与成本可见性 — ✓ 2026-11-25（commits `9c9f88e`、`e8715a6`）

- 训练能力：让成功与失败运行都能回答“做了什么、花了多久、花了多少 token、为什么停止”，并保持 trace 与权威业务状态一致。
- 数据边界：持久化 AgentRun 的用户归属、Conversation、终态、模型、起止时间、总耗时、token 汇总、成本与稳定失败原因；ToolCall 记录工具名、状态、耗时和稳定错误码。默认不保存完整 Prompt、密钥、Cookie 或外部正文。
- 生命周期：Run 在 Provider 调用前可观测，在成功、失败、取消或超限后都写入终态；迟到执行者仍受 Conversation fencing token 约束，不能覆盖新一轮 Message 或 Run。
- 可运行 happy path：一次多工具运行可按 `runId` 查到 completed、各步耗时、工具轨迹、token 和成本。
- 可运行 failure path：Provider timeout、达到步数上限和取消都留下 failed/cancelled/max_steps_reached 终态，不残留永久 running。
- 可观察证据：真实 PostgreSQL 集成测试覆盖正常、失败和终态唯一迁移；结构化日志只含内部 ID、模型、工具名、耗时、usage 和错误码。
- 明确不做：接入第三方 tracing 平台、完整 Prompt 归档和面向终端用户的复杂观测页面。

- 验收通过：完整 backend 189 passed；前端 20 files / 84 tests；Ruff check/format、Oxlint、production build 和提交钩子全部通过。
- 可复查测试：`test_send_message_completes_run_and_persists_exchange_atomically`、`test_send_message_failure_persists_run_and_no_messages`、`test_send_message_records_max_steps_without_executing_last_tool`、`test_send_message_records_token_budget_failure`、`test_send_message_cancellation_records_terminal_run`、`test_failed_run_helper_does_not_rollback_caller_transaction`、`test_agent_run_api_returns_owner_visible_trace`、`test_agent_run_api_hides_foreign_and_missing_runs`。
- 关键代码：`backend/app/agent/models.py`、`trace.py`、`trace_service.py`、`orchestrator.py`、`presenter.py`、`router.py` 与 `backend/app/conversations/service.py`；migration `d98af881e896`。
- 学到：成功时 Message、Run completed 和 ToolCall 必须同事务；失败/取消/max steps 只保存 Run/ToolCall，不保存半轮 Message。
- 学到：AgentRunTrace 是 Service 持有并传给 Orchestrator 的可变收集器；成功和异常路径读取同一实例，终态时物化为数据库记录。
- 学到：失败异常携带已创建 runId，LLM/Tool/Conversation/Agent error handler 统一把它写入响应 body 和 `X-Agent-Run-Id`，使 502/504 也可直接查询 trace。
- 学到：查询 API 用 Run + Conversation owner 双条件过滤，缺失和越权同返 404；响应只暴露白名单元数据，不包含 Prompt、Message 或工具正文。
- 面试向：我用 PostgreSQL 保存 AgentRun 状态和 ToolCall span 摘要，把成功 exchange 原子化、失败终态独立持久化，并让成功/失败都用服务端 runId 关联可观测数据；查询接口再通过 owner-scoped 404 和字段白名单提供安全可追溯的 Agent 排障能力。

#### A10.4 MCP 最小闭环 — 进行中

- 训练能力：区分 LLM Function Calling 与 MCP 的 Host/Client/Server 边界；把外部 MCP SDK 类型、异常和生命周期限制在工具层，不泄漏到 Orchestrator 或 LLM Provider。
- 数据流：模型产生应用 `ToolCall` → Registry allowlist → `McpToolAdapter` → `McpClient` → stdio MCP Server → 归一化 `ToolResult`。
- Server 边界：本地 `backend/mcp_servers/travel_places/server.py` 使用真实 MCP SDK 和 stdio JSON-RPC，业务数据为确定性 fixture；它不是 FastAPI 进程内代码。
- 客户端边界：`app/agent/tools/mcp/client.py`、`adapter.py`、`manager.py` 分别负责 SDK 隔离、单工具转换与连接/目录生命周期。
- 明确不做：MCP resources、prompts、sampling、elicitation、OAuth 和动态 Server 选择。

##### A10.4.1 本地 stdio 协议闭环 — ✓ 2026-11-27（commit `1676e64`）

- 可运行 happy path：SDK Client 启动本地 Server，发现 `search_places`，返回结构化博物馆数据。
- 可运行 failure path：缺少必填参数时返回 `isError=True`，不产生结构化结果。
- 可复查证据：`backend/tests/agent/test_mcp_stdio_contract.py`；真实子进程 stdio 契约测试通过。
- 关键代码：`backend/mcp_servers/travel_places/server.py`。
- 学到：MCP Server 是独立 stdio JSON-RPC 进程；工具发现与调用必须通过真实协议测试，不能把直接函数调用当成 MCP 证据。
- 学到：`mcp` SDK 足够实现 Client/Server；`mcp[cli]` 只是开发依赖，不应进入生产运行依赖。

##### A10.4.2a Client 与 Adapter 契约 — ✓ 2026-11-27（commit `1676e64`）

- `SdkMcpClient` 完整遍历分页目录，限制页数与工具总数；目录不完整时整体失败，绝不返回部分列表。
- 工具名与参数在 Host 侧校验；公开名与 MCP 原始名分离。
- Adapter 区分参数错误、MCP 业务错误、调用失败和连接失败，生成来源与观测时间。
- 可复查证据：`backend/tests/agent/test_mcp_client.py`、`backend/tests/agent/test_mcp_adapter.py`。
- 学到：MCP 目录没有完整读取时必须 fail closed；`max_tool_pages` 防无限分页，`max_tools` 防目录膨胀，allowlist 在完整目录确认后再应用。
- 学到：非法参数在 Host Schema 层直接拒绝，不产生 MCP 请求；Server 明确返回 `is_error=True` 时才作为可恢复 ToolResult 交给模型。
- 学到：未知 MCP 调用错误与明确连接断开分别映射为 `mcp_call_failed` 和 `mcp_connection_failed`，不能用断连倒推参数错误。

##### A10.4.2b1 Manager 与资源生命周期 — ✓ 2026-11-27（commit `1676e64`）

- Manager 在应用级生命周期内建立连接，完整发现工具，按 allowlist 过滤并生成 Adapter。
- 目录缺失、重复工具名、公开名称冲突和连接失败均 fail closed；失败时关闭此前已建立的连接，不注册部分工具。
- `AsyncExitStack` 负责逆序关闭；`aclose()` 幂等。
- 可复查证据：`backend/tests/agent/test_mcp_manager.py`，包含真实本地 stdio Server 发现测试。
- 当前验证：MCP 专项 24 passed；完整 backend 213 passed；Ruff check/format 通过。
- 学到：Manager 是应用级资源协调器，不是每请求工厂；成功时只提交完整 Tool 集合，失败时通过同一 ExitStack 回滚所有已进入连接。
- 学到：第二个 Server 启动失败时，第一个连接不会泄漏；启动成功后才保存 `tools` 与 `exit_stack`，形成原子启动边界。

##### A10.4.2b2a ToolRuntime 与 FastAPI lifespan — ✓ 2026-11-30（commit `56c8e33`）

- 将 Manager 加入 `ToolRuntime`，在 FastAPI lifespan 中 `start()`/`aclose()`。
- 把 Manager 返回的完整工具列表与现有天气工具一起注册进 `ToolRegistry`。
- 可复查测试：`backend/tests/test_llm_lifespan.py`、`backend/tests/test_tool_dependencies.py`。
- 可运行证据：MCP 配置指向真实 Server 文件；registry 包含 `get_weather` 和 `mcp_travel_places_search_places`；ToolRuntime 启动或 registry 构造失败会关闭 HTTP/MCP 资源；lifespan 启动失败会关闭 LLM client。
- 关闭顺序证据：`mcp_manager → tool_client → llm_client`。
- 当前验证：目标测试 7 passed；完整 backend 219 passed；Ruff check/format 通过。
- 学到：应用进入 lifespan 后应尽早建立 ExitStack 并登记已创建资源，再启动可能失败的后续依赖，避免构造失败泄漏。
- 学到：构造期资源回滚由 factory 负责，成功返回后的运行期资源由 lifespan ExitStack 负责。

##### A10.4.2b2b Conversation API 完整 MCP 调用 — ✓ 2026-11-30（commit `1211850`）

- 通过非流式 Conversation API 和 fake Provider 触发 MCP ToolCall。
- 证明 Orchestrator 从 Registry 执行 `McpToolAdapter`、取得 MCP ToolResult、再次调用 Provider，并原子保存本轮交换。
- 覆盖 MCP 业务错误可恢复、参数错误不调用 MCP、连接/超时错误不保存半轮消息。
- 可复查测试：`test_send_message_executes_mcp_tool_and_persists_final_exchange`、`test_mcp_tool_business_error_is_recoverable_by_model`、`test_mcp_invalid_arguments_fail_before_client_call`、`test_mcp_technical_failure_does_not_persist_partial_exchange`。
- 可运行证据：成功响应和 `/api/runs/{runId}` 都记录 `mcp_travel_places_search_places`；第二次 Provider 请求包含配对的 ToolCall/ToolResult；历史仅保存完整 user/assistant exchange。
- 失败证据：非法参数不会调用 MCP Client；业务 `is_error=True` 仍由模型完成降级；技术失败返回稳定 502、failed Run 落库、无半轮 Message，lease 最终释放。
- 当前验证：MCP Conversation API 4 passed；完整 backend 223 passed；Ruff check/format 通过。
- 学到：可恢复业务结果是 ToolResult，不是异常；运行期技术故障才是 ToolError 异常并产生 failed AgentRun。
- 学到：Schema 结构合法不代表事实正确；groundedness 仍要通过 ToolResult 约束、提示词和后续 eval 验证。

### A10.5 多工具与多 ToolCall — 进行中

#### A10.5.0 AgentRuntimeContext 与可信当前日期 — ✓ 2026-11-30（commit `bf6f15f`）

- 训练能力：把服务端可信执行上下文与 LLM 消息上下文分离。
- 数据边界：Context 包含 `user_id`、`conversation_id`、timezone-aware `current_time` 和 IANA `timezone`；permissions 等出现真实受权限工具再加。
- Prompt 边界：只把当前日期和时区派生为 system prompt 文本；内部用户身份、会话 ID 不进入模型。
- 可复查证据：`backend/tests/agent/test_agent_context.py` 覆盖非法时区、naive time、跨天更新、身份不泄漏和系统安全约束。
- 可运行证据：“北京今天天气”的 system context 使用服务端当天日期；Tool 通过 `execute(call, context)` 接收可信 Context。

#### A10.5.1 Provider 多 ToolCall 契约 — ✓ 2026-11-30（commit `1f9973b`）

- 训练能力：一次模型响应可携带有序多个 ToolCall，但 Provider 只归一化，不决定执行并发或业务授权。
- 契约：`LlmResponse.tool_calls` 为有序非空 tuple；上下文使用 `LlmToolCallsMessage`；旧 `LlmToolCallMessage` 直接删除，不做持久化兼容。
- 归一化：所有 ToolCall 必须成功解析后才返回，保留 call ID、顺序、arguments 和 Gemini provider metadata；任一调用非法时整批失败。
- 当前执行边界：Orchestrator 暂时显式要求恰好一个 ToolCall；多个调用稳定失败，不静默只执行第一个。
- 可复查测试：`test_provider_normalizes_multiple_tool_calls_in_order`、`test_provider_rejects_entire_batch_when_any_tool_call_is_invalid`、`test_provider_preserves_and_replays_gemini_thought_signature`、`test_tool_call_and_result_map_to_openai_messages`。
- 当前验证：目标 85 passed；完整 backend 245 passed；Ruff check/format 和提交钩子全部通过。
- 学到：ToolCall 属于 assistant 消息；ToolResult 属于独立的 tool 消息，通过 call ID 一一配对。

#### A10.5.2 批量预检与稳定串行执行 — ✓ 2026-11-30（commits `fce5ead`、`d987c3b`）

- 训练能力：在模型一次提议多个工具时，由服务端掌握全量预检、执行顺序和终止权。
- 预检顺序：每步上限 → call ID 唯一性 → 全部 allowlist → `max_steps` → 全部参数 Schema；任一预检失败时不执行该批次任何工具。
- 执行语义：当前批次按 Provider 返回顺序串行执行；可恢复领域错误作为 ToolResult 继续，技术型失败立即终止 Run。
- 上下文：追加一条 `LlmToolCallsMessage` 和按调用顺序排列的多条 `LlmToolResultMessage`。
- 可复查测试：`test_agent_loop_executes_one_batch_of_tool_calls_in_order`、`test_agent_loop_preflights_every_tool_before_executing_any`、`test_agent_loop_rejects_tool_batch_over_limit_before_validation`、`test_agent_loop_rejects_duplicate_call_ids_before_validation`、`test_send_message_records_tool_batch_limit_without_execution`、`test_agent_tool_call_limit_maps_to_stable_response`。
- 当前验证：完整 backend 251 passed；Ruff check/format 与提交钩子全部通过。
- 学到：串行的价值首先是确定执行、Trace、失败和取消语义；并发必须等 A10.5.3 明确只读安全策略后再引入。
- 学到：预检只能阻止尚未执行的非法批次，不能回滚已经执行成功的外部工具副作用；写工具仍需确认和串行策略。

#### A10.5.3 只读工具安全并行 — ✓ 2026-11-30（commit `be0a02a`）

- 为 Tool 增加显式的并发安全声明；不能根据“看起来是只读”自动猜测。
- 全部调用预检成功后，只并行 Host 标记为安全的工具；写工具保持串行。
- 技术失败时取消同批未完成调用，稳定归并 Trace，并保证结果消息顺序与 ToolCall 一致。
- 覆盖兄弟任务取消、部分成功、结果乱序返回但消息顺序稳定和 deadline 边界。
- MCP 工具默认不安全；`parallel_safe_tools` 必须显式配置且属于 allowlist，不能信任 Server annotation。
- 可复查测试：`test_parallel_safe_batch_overlaps_and_preserves_result_order`、`test_mixed_safety_batch_falls_back_to_serial_execution`、`test_parallel_technical_failure_cancels_sibling_and_orders_trace`、`test_agent_deadline_cancels_all_parallel_tools`、`test_build_server_tools_rejects_parallel_safe_tool_outside_allowlist`。
- 当前验证：完整 backend 256 passed；Ruff check/format 与提交钩子全部通过。
- 学到：并行安全的判断依据是只读、无共享可变状态、无兄弟顺序依赖、可取消和资源边界明确，不是“GET 请求”或 MCP 自报只读。
- 学到：`caller_cancelled=True` 只表示外部取消或 deadline；普通兄弟任务取消不会写入 failures，而是在 Trace 中记录 `cancelled`。

### A10.6 远程 MCP — 进行中

#### A10.6.1 Streamable HTTP Transport 最小闭环 — ✓ 2026-11-30（commit `2745615`）

- 接入 MCP SDK v2 Streamable HTTP transport、httpx2 client、SSE event 大小限制和关闭链。
- stdio 与 HTTP 共用 allowlist、工具命名、并行策略、Adapter、Registry 和 Trace。
- 配置边界：`McpServerPolicy` 统一目录/超时/并行策略；stdio 与 HTTP 只拆 transport 字段。
- URL 安全：只允许 HTTP/HTTPS；拒绝内嵌账号密码；非 loopback HTTP 拒绝；SSE 事件大小有上限。
- 生命周期：HTTP client、Streamable transport、MCP session 和清理链由 async context 管理；连接初始化错误稳定映射为 timeout/connection 错误。
- 可复查测试：`test_manager_discovers_and_calls_streamable_http_server`、`test_http_connection_failure_is_a_manager_start_error`、`test_streamable_http_config_rejects_unsafe_url`、`test_streamable_http_config_rejects_invalid_event_size`。
- 当前验证：HTTP 专项 7 passed；完整 backend 263 passed；Ruff check/format 与提交钩子全部通过。
- 学到：远程 transport 只改变 Client 内部连接方式，Adapter、Registry、Orchestrator、ToolResult 和 Trace 契约保持不变。

#### A10.6.2a 静态多 MCP 配置 — ✓ 2026-12-01（commit `08a221f`）

- 训练能力：把多个系统管理的 MCP Server 归一化为同一套内部配置、目录和 Registry。
- 配置契约：`RemoteMcpServerSettings` 包含规范 `server_id`、URL、`SecretStr` token、allowlist、显式并行安全白名单和 SSE event 上限；`extra="forbid"` 阻止配置拼写错误被静默忽略。
- 归一化：`create_mcp_server_configs()` 先构造本地 stdio Server，再为 `Settings.mcp_remote_servers` 中每个远程 Server 构造独立 HTTP config 和 `Authorization: Bearer` header。
- 资源上限：`mcp_max_remote_servers` 限制配置规模；`mcp_max_total_tools` 在 Manager 跨 Server 累计，达到上限后不再连接后续 Server。
- Happy path：两个真实本地 Streamable HTTP Server 分别使用 `places-token` 和 `weather-token`，发现为 `mcp_places_remote_search_places` 与 `mcp_weather_remote_search_places`；两次真实调用来源分别为 `mcp:places_remote` 和 `mcp:weather_remote`。
- Failure path：重复 `server_id`、缺少 URL/token、空 allowlist、并行工具超出 allowlist、Server 数或工具总数超限均失败；单 Server 目录超限或后续连接失败时关闭已进入连接，不提交部分 Registry。
- 可观察证据：`test_create_mcp_server_configs_builds_multiple_remote_servers`、`test_settings_load_multiple_remote_servers_from_json_env`、`test_manager_merges_tools_from_multiple_servers_in_config_order`、`test_manager_rejects_total_catalog_before_connecting_later_server`、`test_manager_calls_two_http_servers_with_independent_tokens`。
- 当前验证：Streamable HTTP 专项 9 passed；完整 backend 278 passed；Ruff 与提交钩子前端测试/build 通过。
- 学到：多 Server 的工具预算是全局资源，不是每 Server 独立预算；否则每个 Server 都“合规”，合起来仍可能让模型上下文和工具选择空间失控。
- 学到：启动期 MCP 失败没有 AgentRun/runId；应从 Settings 校验、`McpToolManager.start()` 异常、ExitStack 回滚及 `create_tool_runtime` 的 client 关闭顺序定位。
- 学到：配置生成正确和真实 transport 成功是两份证据；只有两个 HTTP Server 各自验证 token 并完成调用，才能证明多 Server 与 credential 隔离真正闭环。

#### A10.6.2b 静态 MCP 认证与安全收口 — ✓ 2026-12-01（commit `f8a9aad`）

- Header 契约：每个 transport header 名称必须非空、ASCII、合法且大小写不敏感唯一；值不能为空、带首尾空白或包含 CRLF/NUL。配置错误不输出 header 值。
- Transport 契约：`httpx2.AsyncClient` 显式 `follow_redirects=False`；非 loopback HTTP 与 URL 内嵌 credentials 继续拒绝。
- 错误分类：`ReadTimeout` 等 timeout 必须先于 `HTTPError` 匹配；直接或 ExceptionGroup 中的取消、timeout、connection 分别稳定映射。
- 脱敏边界：业务异常在离开 `except` 后抛出，不保留底层 HTTP `__cause__` 或 suppressed `__context__`；未知 SDK 异常通过有注释的 fallback fail closed。
- Happy path：两个受保护 HTTP Server 使用各自 token 完成发现与调用，`ToolResult` JSON 不包含 credential。
- Failure path：真实 401 统一返回 `mcp_connection_failed`，异常与 DEBUG 日志不含正确/错误 token；307 不跟随；重复、非法和 CRLF header 在网络前拒绝。
- 可复查测试：`test_http_authentication_failure_is_sanitized`、`test_http_redirect_is_not_followed`、`test_http_start_maps_transport_failure_to_stable_tool_error`、`test_streamable_http_config_rejects_unsafe_headers`。
- 当前验证：Streamable HTTP 专项 16 passed；完整 backend 285 passed；Ruff 与提交钩子前端测试/build 通过。
- 学到：认证失败与网络失败对前端使用通用稳定错误，不为排障暴露远端状态、URL 或凭据；内部定位依赖 error code、错误类型和已有 runId/启动日志边界。
- 学到：拒绝重定向是固定信任边界策略，不是只在疑似 SSRF 时才启用；任何目标变化都必须重新经过配置与授权。

#### A10.6.3 内置 MCP 配置加载器 — ✓ 2026-12-01（commit `d3a4786`）

- 单一配置源：`backend/config/mcp/builtin.yaml` 是唯一内置 Server 定义；env 只保存 `token_env` 指向的真实密钥和全局运行参数，不再保留 `MCP_REMOTE_SERVERS` 或 `RemoteMcpServerSettings`。
- Schema：Pydantic discriminated union 按 `transport` 区分 stdio 与 Streamable HTTP，`extra="forbid"` 拒绝未知字段；allowlist 非空，并行白名单必须是 allowlist 子集。
- Credential：每个远程 Server 必须有独立 `token_env`；缺失变量启动失败，复用同一 token_env 直接拒绝，多个 Server 在配置期受 `mcp_max_remote_servers` 限制。
- stdio 边界：YAML 只能填写受控 `entrypoint`，不能指定任意 command；Loader resolve 路径后检查必须位于 backend root 内且目标文件存在，实际命令固定为 `sys.executable`。
- YAML 安全：使用 SafeLoader 并额外拒绝 duplicate key；文件缺失、非法 YAML、未知 transport/schema 都 fail closed。
- Happy path：YAML 本地 stdio Server 生成 `McpServerConfig`；两个远程 Server 分别从两个 env 变量生成独立 `StreamableHttpMcpServerConfig`，repr 不含 secret。
- Failure path：缺 token、共享 token_env、重复 YAML key、未知 transport、未知字段、非法 parallel allowlist、路径穿越和远程 Server 超限均有测试。
- 可观察证据：`test_load_builtin_config_builds_stdio_server`、`test_load_builtin_config_builds_remote_servers_with_own_tokens`、`test_load_builtin_config_rejects_shared_token_env`、`test_load_builtin_config_rejects_duplicate_yaml_key`、`test_load_builtin_config_rejects_stdio_path_outside_root`。
- 当前验证：配置加载/依赖专项 16 passed；完整 backend 288 passed；Ruff 与提交钩子前端测试/build 通过。
- 学到：配置格式不能为了“兼容”长期保留两套；迁移期双轨会把确定的架构问题拖成永久分支。学习项目应在边界稳定后直接删除旧路径。
- 学到：YAML 只描述 non-secret intent，env 只提供引用目标和 secret value；Manager 最终只接收统一内部 dataclass，不感知配置格式。
- 学到：配置边界也应 fail closed，尤其 duplicate key、路径穿越和共享凭据，不能依赖人工 code review。

#### A10.7 工具事件 SSE — ✓ 2026-12-02（commits `ccf91be`、`ac7887d`、`9be0452`、`97c4bcb`、`bd2e07c`、`84bee3f`）

- Provider 流：`OpenAICompatibleProvider.stream()` 统一输出 text delta、完整 ToolCalls 和 usage；Gemini 缺失 ToolCall index 时按唯一 call ID 聚合，有 index 时按 index 稳定排序。
- Agent 事件：`ToolStartedEvent`、`ToolCompletedEvent`、`ToolFailedEvent` 和 `AgentRunStartedEvent` 形成应用内部事件；领域 ToolResult error 使用 completed，技术故障使用 failed，校验失败标记 validation phase。
- SSE 映射：`run.started → tool.started → tool.completed/failed → text.delta* → run.completed`；直接回答则 `run.started → text.delta* → run.completed`，中途失败使用 `run.failed`。
- 单一执行路径：非流式与 SSE 共用 `send_message()` / `run_agent()`；前端只解析应用 SSE，不认识 Gemini chunk、MCP JSON-RPC 或 Adapter。
- Run ID：SSE 使用已持久化的真实 `AgentRun.id`，不再生成 transport UUID；`/api/runs/{runId}` 可查询同一次 Run。
- 前端：Zod 校验 `tool.*`，按 call ID 合并工具进度并展示 Using/Used/fallback 状态；最终文本仍逐 delta 展示。
- 可复查测试：`test_agent_loop_emits_started_and_completed_for_successful_tool`、`test_agent_loop_emits_validation_failure_without_started_event`、`test_provider_streams_tool_calls_without_index_using_call_ids`、`test_stream_message_emits_tool_lifecycle_events`、`test_stream_message_emits_deltas_and_completed_with_persisted_messages`。
- 当前验证：完整 backend 304 passed；frontend 85 passed；PR #39 Backend/Frontend CI SUCCESS。
- 学到：Tool 事件由 Agent 层产生，Provider 只产出完整模型响应；前端不需要知道工具或模型供应商，Agent 也不依赖供应商 chunk 结构。
- 学到：SSE 的 `runId` 必须是审计资源 ID，不是传输关联随机值；字段形状相同不代表语义相同。

#### A10.7.5 本地高德 MCP 接入 — ✓ 2026-12-02（commits `77ec4a9`、`20437dc`、`f920c94`、`1387fb9`）

- 训练能力：把真实第三方业务能力接入统一 MCP Host，同时保持 allowlist、Schema、超时、安全结果和 Trace 边界。
- 配置：本地 `@amap/amap-maps-mcp-server@0.0.8` 作为 stdio Server；YAML 固定 runner、工具 allowlist 和 `text_json_tools`，只向子进程注入 `AMAP_MAPS_API_KEY`。
- 首批能力：开放 geo/regeocode、地点搜索、周边搜索、步行/驾车/公交/骑行路线、距离和天气共 11 个只读工具；默认串行。
- 结果边界：高德真实返回 `structuredContent=None`、JSON 位于 text content，因此仅对具体 Tool 的 `text_json_tools` 白名单解析有界 JSON object，不做 Server 级文本猜测。
- 真实链路：Gemini 实际提议两个 geocoding、一个 distance、一个 walking、一个 driving ToolCall；五条 Amap 工具调用全部成功，最终生成王府井到天安门 2.1km、步行约 28 分钟的 grounded 回答。
- 可复查测试：`test_load_builtin_config_builds_npx_server_with_env_allowlist`、`test_load_builtin_config_resolves_stdio_env_from_dotenv`、`test_adapter_parses_configured_text_json_result`、`test_build_server_tools_rejects_text_json_tool_outside_allowlist`。
- 文档：`docs/local-amap-mcp.md` 记录应用配置、Inspector 本地安装和工具调试；真实 Key 只存在 gitignored `.env`。
- 学到：本地 MCP 只代表 Host→MCP 是 stdio；该 Server 内部仍用 HTTPS 访问高德 API，不等同于远程 Streamable HTTP MCP。
- 学到：结果格式按具体 Tool 声明，不能假设同一 Server 的所有工具统一返回 structuredContent。
- 明确不做：高德 OAuth、用户自带高德 Key、任意命令/Server、地图 UI 大改或把高德 API Key 发给浏览器/模型。

#### A10.8 固定 Agent Eval 回归集 — ✓ 2026-12-02（commits `48ca443`、`eac8a7e`）

- 训练能力：用确定性场景证明 Agent 的可靠性、安全边界、资源生命周期和成本，不以真实模型的一次演示或整段措辞相同作为通过标准。
- 单一数据源：`backend/tests/evals/dataset.py` 统一维护 16 个 Case 的稳定 ID、标题、能力分类、执行层和 Agent 输入；测试文件只执行，Report 只汇总，不重复维护分类表。
- Agent Case：覆盖直接回答、原生/高德混合工具、领域错误后不伪造事实、非法参数、Prompt Injection 未知工具、技术失败、`max_steps`、token 和 Provider 失败。
- MCP Case：真实 `McpToolManager`、`McpToolAdapter`、Registry 和 Agent Loop 参与执行，只替换 transport；覆盖双 Server 同名远端 Tool、独立 token 不泄漏、领域错误恢复、调用中断连和后续 Server 启动失败回滚。
- Runtime Case：取消不执行工具并传播 `CancelledError`；deadline 使用零预算而不是依赖短 sleep，成功/失败/取消/上限均有终态。
- 报告：`uv run pytest tests/evals --agent-eval-report=artifacts/agent-evals/report.json` 生成 JSON 和自包含 HTML；展示总体与能力域 pass rate、token、估算成本、Provider/Tool 调用数、平均/P95 耗时。
- 分数边界：`pass_rate` 是确定性契约通过率，不是 LLM 主观质量分；不生成模糊加权总分，真实 Gemini/高德 smoke 单独运行。
- Mutation 证据：故意破坏 `max_steps` 后 `max_steps` Eval 稳定失败，恢复生产逻辑后重新通过。
- 当前验证：16/16 计分 Case 通过，349 token，估算成本 `$0.000432`；完整 backend 324 passed，frontend 86 passed，PR #40/#41 Backend/Frontend CI SUCCESS。
- 文档：`docs/agent-evals.md` 记录 Dataset、Score、运行方式、覆盖矩阵和 DeepEval/Inspect AI 后续真实模型评测边界。
- 学到：固定 Fake Provider/Tool 是为了消除模型随机性、外部网络和成本，不是替代生产组件；关键安全场景仍走真实 Manager/Adapter/Agent。
- 学到：Eval 失败应先怀疑代码回归；Eval 全过但线上仍失败时，再查模型漂移、外部 MCP 或配置环境。
- 明确不做：用 LLM Judge 替代权限/生命周期断言、把付费网络调用塞进 CI 阻断项、维护第二份 Case 分类数据。

### A10.9 用户级 MCP 凭证抽象 — 暂停

- 训练能力：把 MCP Server 配置与当前用户凭证分开，保证不同用户不会串用 token。
- 定义 `McpCredentialProvider`，按服务端可信 `user_id + server_id` 解析凭证；用户身份不能来自模型参数或请求 body。
- 第一版使用 fake/in-memory credential store，覆盖用户 A/B 交错调用、无凭证、过期和隔离失败。
- 用户专属连接必须按 `user_id + server_id` 隔离，不能复用应用级固定-header Session；先保证正确性，再考虑连接池。
- 可观察证据：用户 A 的 token 不出现在用户 B 的请求、日志、Trace 或响应中。

### A10.10 MCP OAuth 接入与 Token 存储 — 暂停

- 实现 OAuth 连接、Callback、state + PKCE、Access Token / Refresh Token 交换和刷新。
- Token 使用成熟加密方案落库，密钥来自环境变量或 Secret Manager；密钥不可写入数据库。
- 刷新使用数据库锁或单飞机制，避免并发刷新覆盖；支持过期、撤销和断开连接。
- 先用本地 fake OAuth Server 验证协议与用户隔离，第三方 Provider 只做单独 smoke。
- 明确不做：把 MCP Access Token 直接转发给下游第三方 API，或把 token 返回前端。

### A10.11 MCP Consent、Run 暂停与恢复 — 暂停

- 训练能力：把缺少用户授权建模为可暂停、可恢复的 Agent Run，而不是普通工具失败。
- 增加持久化 `WAITING_FOR_AUTHORIZATION` 状态、checkpoint、SSE `mcp.authorization_required` 和 `POST /api/runs/{runId}/resume`。
- 暂停时释放 Conversation lease；恢复时重新获取 lease 与 fencing token，并校验 Run owner、状态、授权结果和 pending ToolCall。
- Checkpoint 只保存恢复所需的最小字段，不保存 Cookie、token 或完整聊天历史；未知执行结果不能自动重放。
- 明确不做：OAuth Callback 直接恢复 Run、用前端授权弹框替代服务端权限校验，或把工具审批与 OAuth 授权共用同一状态。

### A10.12 用户自定义 MCP 与 SSRF 防护 — 暂停

- 用户自定义 Server 只允许远程 Streamable HTTP，禁止任意 stdio command、loopback、私网、云元数据地址和危险端口。
- 对 DNS 解析后的实际连接地址再次校验，禁止 DNS rebinding 和跨安全边界重定向。
- 增加请求体、SSE event、工具数量、超时和每用户 Server 配额；删除 Server 时同步撤销凭证。
- 明确不做：用户提交任意命令、将用户配置直接注入全局连接，或信任 MCP Server 自报的工具权限。

### A10.13 LangGraph 对照实验 — 已由 Phase V1 取代

- 2026-12-04 路线调整：LangGraph 不再等待 A10.11，也不再只是可选对照实验。
- 新的主开发线是 Phase V1 的 Travel Planner Agent V1，从最小 Graph 逐步建设到 API/SSE、checkpoint 和生产化。
- 旧 Agent 只作短期回退，V1 切换后删除；Provider、Tool/MCP、Trace、SSE 和业务持久化仍是共享基础设施。
- 不能用 LangGraph 替代认证、资源所有权、Tool allowlist、MCP Client/Adapter 或业务数据库边界。

### UI-1 Design Tokens 与可访问性基线 — ✓ 2026-12-02（commit `6398acb`）

- 训练能力：把品牌色、文字、表面、边框、间距、圆角和阴影提升为应用级语义约束，让组件只表达用途，不复制视觉值。
- 范围：建立 CSS Variables、迁移现有组件硬编码样式、统一焦点环和触控目标；不修改组件结构、ChatRun、请求、缓存或认证逻辑。
- 主题：弃用绿色品牌色，采用低饱和石墨灰；用户消息与结构块使用深石墨色，错误保留低饱和红色，警告保留琥珀色。
- 对比度：主文字 14.60:1、次级文字 6.39:1、提示文字在次级表面 4.87:1、白字主按钮 9.73:1、错误文字 6.63:1，均达到正文 4.5:1 基线。
- 关键代码：`frontend/src/index.css` 是 Token 唯一来源；Chat、Auth、Modal、Sidebar 和 AccountMenu 通过语义变量消费。
- 文档：`docs/design-system.md` 记录颜色、排版、间距、形状、可访问性与组件边界。
- 可复查证据：20 个前端测试文件 / 86 tests passed；Oxlint 0 error；production build 和 bundle budget 通过；commit hook 再次执行 lint、测试与 build。
- 明确不做：本轮不实现移动导航、消息轨道、Composer 自动增长、Tool Activity 或 Reasoning 展示。
- 学到：统一主题的关键不是“把所有颜色变灰”，而是先分清语义角色，再让主题实现成为可替换的 Token 层。
- 学到：组件测试通过不能证明视觉可访问；对比度、触控面积、焦点可见性和真实视口仍需独立证据。
- 面试向：我把 UI 主题从分散的实现值收敛为语义 Token，并把颜色、间距、形状和焦点纳入统一约束，使后续视觉迭代不需要触碰 ChatRun 等业务状态。

## Phase V1 — LangGraph Travel Planner（2026-12-04 起）

- 目标：用真实旅行规划需求掌握 LangGraph 的 StateGraph、State、Node、Edge、条件路由、有限循环、Checkpoint、stream 和生产化边界。
- 架构唯一来源：`docs/architecture.md` 8.8 与 Phase 4L。
- 主线策略：直接实现 Agent V1；Graph 从 G1 真实需求提取逐步扩展到 G8，旧 Agent 只作短期回退，切换验收后删除。
- 分层策略：Workflow 控制主流程，LLM 只负责需求理解与内容生成；预算、校验、必去景点覆盖和重规划次数由 Python 负责。
- 复用策略：认证、Conversation ownership/lease、Provider、Tool Registry、MCP、Trace、SSE 和 Message 持久化继续作为稳定基础设施。

| 阶段 | 数据流位置 | 训练能力 | 可运行验收 | 可观察证据 |
|---|---|---|---|---|
| G1 需求提取 Graph | 原始消息 → 结构化 draft | Provider、结构化 ToolCall、Context、最小 StateGraph | `START → analyze_requirements → END` 真实调用 Provider；任意城市不依赖白名单 | ToolCall、draft、usage、Studio 图 |
| G2 需求门禁 | draft → 可信 TravelRequest | Pydantic、默认值、assumptions、确定性门禁 | 合法需求产出 `TravelRequest`；缺目的地或非法输入不进入规划 | issues、澄清、`RequirementGateResult` |
| G3 基础规划 | 可信请求 → 候选行程 | 第二次结构化 LLM 调用、费用分项 | 真实生成逐日计划和模型估算费用 | generated plan、usage、节点调用 |
| G4 校验与修复 | 候选行程 → 合格输出 | Python 硬规则、conditional loop、最多两次修复 | 天数/必去景点/预算失败会重生成；超限后 warnings 终止 | 校验 code、attempts、预算总和 |
| G5 V1 JSON API | Graph 结果 → 业务持久化与 HTTP | Conversation lifecycle、事务、AgentRun | 完整 `/api/v1/conversations` 列表、创建、历史和消息发送可用 | HTTP 契约、Message/Run、lease |
| G6 V1 SSE | Graph 阶段 → 应用事件 → SSE | stream、取消、事件映射 | 可观察 stage 和修复进度；取消无半轮 Message | 事件顺序、cancelled Run、lease 释放 |
| G7 Research | 需求 → 外部事实 → 规划 | Tool/MCP 复用、并行查询和降级 | 景点/天气/餐饮/交通有来源；工具失败不伪造事实 | ToolCall 轨迹、source、observed_at |
| G8 生产化与清退 | 全链路 | Trace、eval、Checkpoint 基础、旧 Agent 删除 | 完整成功/失败/取消矩阵通过；旧路径删除后共享设施回归通过 | run/tool/node 轨迹、eval 报告、删除 diff |

### G1 真实需求提取 Graph — ✓ 2026-12-04（commit `69c0c1e`）

- 训练能力：掌握 Context、State、Node、Edge、结构化 ToolCall、`compile()` 和 `ainvoke()`；Graph 第一版使用真实 Provider，不用固定城市或预填 draft 冒充分析。
- 目标 graph：

```text
START → analyze_requirements → END
```

- 关键代码：`app/planner/models.py`、`structured.py`、`context.py`、`state.py`、`nodes.py`、`graph.py`、`backend/langgraph.json`、`tests/planner/test_graph.py`
- 数据边界：`user_message` 和 `request_draft` 属于 Graph State；Provider、当前时间、时区、Conversation 历史与 Trace 属于运行 Context；DB Session、密钥和 Cookie 不进入两者。
- Provider 边界：`submit_travel_request` 是结构化输出契约，不是可执行 Tool，也没有 `execute()`；模型返回后只校验唯一 ToolCall、工具名和 Pydantic 参数。
- 失败策略：普通文本、未知 Tool、多个 ToolCall 和非法参数均抛出 `StructuredOutputError`；Provider usage 在解析失败前也会累计，便于定位已产生成本。
- 安全边界：Conversation 历史禁止包含 system message，避免历史内容注入新的系统指令。
- 可复查测试：需求提取成功与失败矩阵、Context 防护、Graph 拓扑、显式 Context 泛型和 Studio runner；`tests/planner` 12 passed，完整 backend 338 passed，Ruff check/format 通过。
- 可视化证据：`langgraph validate` 识别 2 个 Graph；`travel_planner` 是唯一业务拓扑，`travel_planner_studio` 只负责从后端配置创建真实 Provider 与 Context 并执行同一个编译 Graph，不复制 Node/Edge。
- 验收回答：能解释 ToolDefinition 与可执行 Tool 的区别、`user_message + history → Provider ToolCall → TravelRequestDraft → request_draft` 的数据流，以及失败时通过 `StructuredOutputError` 和 Trace usage 定位。
- 学到：LangGraph 的图结构错误会在 `compile()` 立即暴露；`START` / `END` 是特殊常量。结构化 ToolCall 解决的是 Schema 与响应边界，不是自动执行能力。
- 学到：Graph State 只放业务转换结果，Provider 等短生命周期依赖通过 Context 注入；空 `__init__.py` 可避免导入模型时意外加载和编译整张 Graph。
- 面试向：我用一个真实、单节点的 LangGraph 纵向切片建立 Provider 到领域对象的信任边界，以 Pydantic Tool Schema 约束模型输出，在 Context 中隔离运行依赖，并用失败矩阵证明普通文本、错误工具和非法参数不会进入 State。
- 明确不做：默认值、澄清条件边、行程生成、修复循环、Tool/MCP、`/api/v1` 和持久化。

### G2 确定性需求门禁 — ✓ 2026-12-04（commit `2ab8dcc`）

- 训练能力：建立模型输出 DTO 到可信领域对象的边界，用纯 Python、Pydantic 和 LangGraph State 组合默认值、assumptions、问题列表与终止状态。
- 目标 graph：

```text
START → analyze_requirements → validate_requirements → END
```

- 关键代码：`app/planner/config.py`、`models.py`、`validation.py`、`state.py`、`nodes.py`、`graph.py`、`context.py`、`studio.py`、`tests/planner/`
- State 数据流：`analyze_requirements` 只写 `request_draft`；`validate_requirements` 写一个 `requirements: RequirementGateResult`，其中统一承载 `request`、`assumptions`、`warnings`、`issues`、`clarification_question` 和门禁 `status`。
- 可信请求：合法 draft 经显式字段映射构造 `TravelRequest`；缺少天数、人数、风格时使用 Planner 本地默认值，并分别记录 assumptions，未知预算、日期和偏好不会被虚构。
- 澄清策略：缺目的地、目的地歧义、非法天数/人数/预算或日期范围都进入稳定 issue codes；多个问题去重后以换行聚合，`request=None + needs_clarification`，Graph 正常结束，不进入后续规划。
- 失败边界：普通文本、错误 Tool、多个 ToolCall 和非法参数抛 `StructuredOutputError`；门禁声称 ready 却缺目的地或最终领域模型非法时抛 `RuntimeError`，表示代码不变量损坏。
- 配置边界：`PlannerSettings` 位于 `app/planner/`，是直接本地定义、不可变的默认配置；通过 `PlannerContext` 注入，不读取全局 env，不进入 State，Node 不直接读取全局 Settings。
- 可复查测试：`tests/planner` 31 passed，覆盖合法请求、任意城市、缺目的地、目的地歧义、默认 assumptions、非法语义字段、多问题澄清、本地配置边界、Studio 注入和 G2 拓扑。
- 工程证据：Ruff check 通过、122 个 backend 文件 format 检查通过、`langgraph validate` 识别 2 个 Graph；提交 hook 额外通过 frontend 130 tests、production build 与 bundle budget。
- 验收回答：能解释 `draft → RequirementGateResult → request_ready/needs_clarification` 状态流；能区分领域缺信息、Provider 契约失败和代码不变量错误；能说明配置为何属于 Context 而不是 State。
- 学到：Pydantic 结构化输出只证明“字段形状符合模型”，不证明业务信息足够；默认值必须与用户明确输入分开记录，确定性规则应在 Python 中执行并可独立测试。
- 学到：Graph State、函数 Result 和 Node update 不应重复维护同一字段表；中立模型契约比在 State 中展开六个字段更容易扩展和复用。
- 面试向：我把模型输出与可信领域对象隔开，用确定性门禁统一默认值、业务问题和终止状态，并把运行配置放在不可变 Context 中，使同一 LangGraph 能通过 fake Provider 和不同配置稳定回归成功与澄清路径。
- 明确不做：条件边、行程生成、计划校验/修复、Tool/MCP Research、`/api/v1`、持久化与 SSE；这些从 G3/G7 开始。

### G3 基础规划与条件路由 — ✓ 2026-12-04（commit `c561a9b`）

- 训练能力：根据业务门禁状态做条件路由，在可信 `TravelRequest` 之后执行第二次结构化 LLM 调用，并用 Trace 区分实际模型调用顺序与 Graph 节点身份。
- 目标 graph：

```text
START
  ↓
analyze_requirements
  ↓
validate_requirements
  ├─ needs_clarification → finalize → END
  └─ request_ready → generate_itinerary → END
```

- 条件边界：`route_after_requirements` 只读取 `RequirementGateResult.status`；需要澄清时保留 issues 与 clarification question 并正常终止，不调用规划 Provider。
- 可信输入：`generate_itinerary` 要求 `status=request_ready` 且 `request` 存在；不一致状态抛 `RuntimeError`，因为它属于 Graph 代码不变量损坏，不是用户信息不足。
- 结构化输出：`submit_itinerary` Tool Schema 由 `TravelPlanDraft` 生成，唯一 ToolCall 通过 Pydantic 校验后才写入 `generated_plan`；普通文本、错误工具、多 ToolCall 和非法参数均 fail closed。
- 候选模型：逐日活动包含标题、描述、地点和时间段；费用使用独立分项和统一币种，模型不返回总额，G4 再用 Python 求和。
- 输出稳定性：Planner 的结构化请求使用 `tool_choice="required"` 与 `temperature=0`；普通 Agent 聊天仍默认 `auto`，因为直接回答也是合法结果。
- Provider 边界：DeepSeek 使用 `deepseek-chat` 与 8192 输出额度；结构化节点不解析供应商原始事件，也不会把 `reasoning_content` 当成用户可见回答。
- Trace：`AgentRunTrace` 自动分配递增 step，并记录 `ModelResponseTrace(node, step, usage)`；`analyze_requirements` 与 `generate_itinerary` 使用稳定节点名，重复规划不会产生伪造或跳号。
- 可复查测试：`backend/tests/planner/test_graph.py` 覆盖成功、澄清、第二次非法计划仍记录 usage、条件边拓扑与 ToolChoice；`test_plan_models.py` 覆盖币种、费用和连续天数；`test_trace.py` 覆盖自动步骤与 usage 累加。
- 真实 smoke：DeepSeek 完成里斯本 5 天计划，`status=request_ready`、`currency=CNY`、10 个费用分项；Trace 为 `(1, analyze_requirements)`、`(2, generate_itinerary)`，累计 usage 为 input 2493 / output 2682。
- 工程证据：完整 backend 366 passed、frontend 130 tests passed，Ruff check/format、production build、bundle budget 与 `langgraph validate` 均通过。
- 验收回答修正：`needs_clarification` 仍返回结构化 issues 和澄清文本，不是空响应；Provider JSON/空响应错误是 `LlmProviderError`，已解析 ToolCall 的 Schema 错误是 `StructuredOutputError`，Graph 不变量错误才是 `RuntimeError`。
- 学到：业务分支应由确定性门禁结果驱动，结构化节点不能让模型自行决定是否提交工具；Provider、结构化契约和 Graph 内部错误必须使用不同边界。
- 学到：Trace 元数据应由收集器维护身份与顺序，业务 Node 不应硬编码自己处在整条执行链的第几步。
- 面试向：我用 LangGraph 条件边把“可信需求”与“内容生成”串成显式状态机，以 required ToolCall 和 Pydantic 模型建立模型输出边界，再用自动编号 Trace 证明成功、澄清和非法输出的调用顺序与成本。
- 明确不做：G4 的天数/必看景点/预算硬校验与有限修复、G5 API/持久化、G6 SSE、G7 Research；也不承诺 Gemini/GLM 对当前复杂 Schema 的供应商特化兼容。

### G4 计划校验与有限修复 — ✓ 2026-12-04（commit `7eeb052`）

- 训练能力：把 LLM 内容生成、确定性计划校验、有限重试、定向修复和稳定降级组合成有明确终止路径的 LangGraph 状态机。
- 目标 graph：

```text
START
  ↓
analyze_requirements
  ↓
validate_requirements
  ├─ needs_clarification → finalize → END
  └─ request_ready → plan_day ↔ validate_day / advance_day
                                      ↓
                              assemble_itinerary
                                      ↓
                                validate_plan
                                  ├─ 通过 → finalize → END
                                  ├─ 未超限 → prepare_plan_repair → plan_day
                                  └─ 达到上限 → finalize_with_warnings → END
```

- 按日生成：`plan_day` 每次只提交一个 `submit_day_plan` ToolCall；模型不返回日期、day number、计划标题、币种或总费用，Python 在 `assemble_itinerary` 中确定性分配。
- 单日校验：`validate_day` 检查活动数量必须在 1—8 个之间；失败后只重试当前天，最多 3 次。截断、非法结构和业务校验失败使用不同 issue code。
- 全局校验：`validate_travel_plan` 检查天数、活动密度、必去景点覆盖、费用分项、币种和预算；全局预算或 coverage 问题最多触发 2 次定向修复，并且只替换目标日期。
- 降级终止：单日重试耗尽时返回已完成日期的 partial plan；全局修复耗尽时保留最后候选计划、费用总额和未解决 issues，不伪装成成功计划。
- 预算边界：需求分析默认 2048、单日规划默认 4096；启动 Studio 和创建 `PlannerContext` 时校验任务预算不超过当前 Provider `max_output_tokens`，配置矛盾在模型请求前失败。
- 配置边界：`CONFIG_SOURCE=dotenv|environment` 显式选择唯一配置来源；API 和 Studio 在启动边界输出脱敏 `ResolvedLlmConfig`，进程环境与 `.env` 不再隐式混合。
- 数据上限：最终 planning notes 上限按 `30 天 × 每天 5 条 + 默认币种说明 = 151` 推导，避免 17—30 天行程在最终组装时才触发 Pydantic 上限错误。
- 可复查测试：`tests/planner/test_graph.py` 覆盖顺序规划、局部修复、修复耗尽、预算定向修复、must-visit 修复、结构化失败、输出截断、30 天计划与 Context 预算预检；`test_validation.py` 覆盖计划硬规则。
- 工程证据：完整 backend 393 passed、frontend 130 passed、Ruff check/format、frontend production build、bundle budget 与 `langgraph validate` 识别 2 个 Graph 全部通过。
- 启动证据：Studio 实际日志为 `service=studio provider=glm model=glm-5.3-flash max_output_tokens=8192 source=dotenv api_key_configured=true`，证明运行进程使用的是预期 Provider 与配置来源。
- 学到：有限修复必须同时限制“单日尝试次数”和“全局定向修复次数”；只靠 `recursion_limit` 无法表达业务上允许修复哪一天、为什么修复以及何时降级。
- 学到：同一个输出可能先出现结构化非法、随后合法但违反预算，Node、条件边和校验器必须共享尝试计数，但各自的失败语义不能混用。
- 学到：配置来源、模型能力和任务预算属于三个边界；显式记录最终解析值比继续猜测 `.env`、shell、IDE 或旧进程更可靠。
- 面试向：我把逐日 LLM 生成与 Python 的预算、覆盖和活动密度校验结合成有限修复图，通过单日局部重试、全局定向替换和 warnings 终态控制成本与失败收敛；同时用显式配置来源和启动预检消除 Provider/预算漂移。
- 明确不做：G5 `/api/v1` 持久化、G6 SSE 阶段事件、G7 Research、严格 MsgPack checkpoint 模块注册和跨供应商真实质量对比。

### G4.5 LangChain LLM Adapter — ✓ 2026-12-08（commit `f0ffa24`）

总范围：在 `backend/app/llm_langchain/` 建立不依赖旧 `app/llm/` 类型的新 adapter。LangChain 负责消息、模型调用、tool binding、usage metadata 和 async stream；应用继续负责配置、错误归一、预算、取消和业务安全边界。旧主链路保持可运行。

#### G4.5.1 基础 LLM 接口 — ✓

- 不定义平行的 `ChatRequest`、`ChatResult`、`ChatUsage` 或 `ChatModel` Protocol；直接消费 LangChain `AIMessage`、`usage_metadata`、原生调用参数和 `BaseChatModel`。
- `results.py` 只提供应用 glue：验证完成状态、提取最终文本、要求成功响应必须带 usage、归一基础 Provider 错误；不包装 `ainvoke()`，也不隐藏 `bind_tools()`、`with_structured_output()` 或 `astream()`。
- Node/Service 直接使用 LangChain 能力：文本 `ainvoke()`、工具 `bind_tools()`、结构化输出 `with_structured_output()`、流式 `astream()`，后续重试/降级使用 LangChain Runnable 能力或最小应用策略。
- `factory.py` 构造 DeepSeek/GLM 的 `ChatOpenAI`，固定模型身份、凭证、base URL、Responses transport 和资源生命周期；不定义自定义模型 wrapper。`max_tokens`/temperature 等单次策略只在调用时传入。
- Happy path：fake model 与真实 DeepSeek 各完成一次短回答，保留 provider/model、usage 和耗时，不记录 API Key 或完整 prompt。
- 失败路径：空回答、缺 usage、Provider API 错误和超时均映射为新 adapter 的稳定错误，不返回伪成功。
- 可运行证据：`tests/llm_langchain/test_results.py` 与 `test_factory.py` 通过；一个真实 DeepSeek smoke 成功；`rg "from app\\.llm(\\.| import)" app/llm_langchain` 无结果。

#### G4.5.2 工具调用与结构化输出 — ✓

- Node 直接从 LangChain model 获得 `bind_tools(...)` 或 `with_structured_output(..., include_raw=True)` 后的 Runnable，不在应用层重新定义 tools/structured_output/tool_choice 输入 DTO。
- ToolCall 路径直接消费 LangChain `AIMessage.tool_calls`，工具定义为 LangChain `BaseTool` / `StructuredTool`；执行时直接调用 `tool.ainvoke(tool_call)`，由 LangChain 校验 args schema 并生成 `ToolMessage`。不转换为旧 `app.agent.contracts.ToolCall`。
- 不创建 `StructuredOutputSpec` 或 `StructuredOutputResult` 中间层；静态输出契约直接把 Pydantic 模型类传给 `with_structured_output()`。需要动态 schema 时也可直接传 JSON Schema，仍不维护平行 DTO。
- Provider capability 由真实 smoke 固化：DeepSeek 使用默认 `json_schema`；GLM 使用 `function_calling` + `strict=False`。能力差异集中在小型策略映射中，解析仍完全交给 LangChain。
- 新 Agent 工具体系直接使用 LangChain Tool；旧 Weather/MCP 工具以后通过独立 adapter 迁移，不让旧 Tool 合同决定 V1 结构。
- Happy path：直接 `bind_tools().ainvoke()` 得到可执行 ToolCall；直接 `with_structured_output(include_raw=True).ainvoke()` 得到 `raw + parsed`；原始 `AIMessage` 可回填下一轮。
- 失败路径：结构化工具名不符、多个结构化调用、文本与工具结果并存、非法 JSON 参数、重复 call ID、空响应均 fail closed。
- 可观察证据：三类响应各有测试；结构化数据再由对应 Pydantic 模型校验；至少一次 DeepSeek 结构化输出 smoke。

#### G4.5.3 流式处理 — ✓

- 直接使用 LangChain `astream()` 与原生 `AIMessageChunk`，不创建 `TextDelta` / `ResponseCompleted` 等平行事件 DTO；应用 SSE 事件在 API 集成阶段定义。
- 用 LangChain chunk 加法聚合 `AIMessageChunk`、usage metadata 和 ToolCall fragments；结构化输出不向业务层泄漏中间 JSON 文本。
- 消费端提前关闭或任务取消时必须关闭上游异步流，不能只停止迭代。
- 重试只允许发生在没有任何 chunk 返回时；已返回任意 chunk 后的错误立即上抛给前端，不缓存、不重放、不重复计费。
- Happy path：文本流产生有序 deltas 和唯一完成事件；工具流只产生最终 ToolCall 完成事件。
- 失败路径：空流、残缺 ToolCall、无 usage、流中 Provider 错误和取消关闭均有确定性测试。
- 可观察证据：事件序列快照与 fake upstream 的 `aclose()` 记录；本阶段只建立 adapter 事件，不改造现有 `/api` SSE；Agent/SSE 业务映射在后续 API 集成步骤完成。

#### G4.5.4 工程化 — ✓

- 只支持 DeepSeek/GLM；两种 Provider 都固定走 Responses API，不提供 Chat Completions 回退或隐式 Provider 路由。
- 超时、瞬时错误有限重试、显式 fallback、累计 token 预算和安全流式重试分别建模；业务错误、解析错误、认证错误与取消不自动重试/降级。
- 空 Provider 环境变量安全归一为 `None`，全局 Provider 类型保留旧 Gemini/OpenAI 兼容；新 LangChain runtime 自己限制为 DeepSeek/GLM。
- 可复查证据：`tests/llm_langchain` 44 passed，完整 backend 491 passed，frontend 130 passed；Ruff、format、Pyright 和 production build 通过。
- 真实 smoke：DeepSeek 文本/ToolCall/结构化/流式通过；GLM 文本、ToolCall、`function_calling` 结构化、21-chunk 流式通过，usage 可读取。
- 明确不做：把 AgentRun ownership、lease、授权、业务 Trace 或 SSE 协议交给 LangChain；这些仍属于应用 Runtime/Service。

### A11 RAG 知识检索工具 — 后续

- 训练能力：检索增强生成与来源约束。建立一个小型旅行知识库，完成解析、分块、metadata、索引、Top-K 检索和带来源结果。
- 首个实现优先使用 PostgreSQL 全文检索做 baseline；有明确语义检索需求和数据指标后再引入 pgvector，不先增加独立向量数据库。
- 验收：固定问题能检索到正确片段；无结果时明确降级；回答带可追溯来源；检索超时/失败进入现有 Tool 错误边界；eval 检查检索命中与 groundedness
- 明确不做：把所有聊天消息自动当知识库，或把 RAG 与长期用户记忆混为一谈

### A12 Conversation 历史治理与高级压缩 — 后续

- 训练能力：让长 Conversation 在 token、延迟和成本上限内保持可用。实现稳定分页、保留策略、摘要压缩和质量评估。
- 验收：固定长会话 eval 比较截断与摘要策略；压缩后可引用必要事实且来源可追溯；失败时能降级到确定性预算；用户可查看和删除历史
- 明确不做：把聊天日志直接当长期记忆

### A13 长期记忆工具 — 后续

- 训练能力：用户级长期记忆的写入、检索、更新、冲突和删除。记忆不是原始聊天日志，而是来源明确、可管理的稳定事实或偏好。
- 验收：只有符合规则或经用户确认的事实写入；按 `user_id` 强制过滤；支持查看和删除；冲突有更新时间/确认策略；检索失败不影响普通聊天
- 明确不做：未经用户同意自动保存敏感内容

### A14 Trip 权限、私有知识与写入工具 — 后续

- 训练能力：服务端资源归属与成员权限。模型或用户传入的 `trip_id` 是不可信输入，必须结合当前用户查数据库确认成员关系。
- 目标：建立最小 Trip / TripMember；为 `save_itinerary_item(trip_id, ...)` 和 Trip 私有 RAG 复用统一授权边界；非成员行为不泄露资源是否存在。
- 验收：未认证 401；非成员访问真实 Trip 返回 404；伪造 `trip_id` 的工具调用无法读取或写入；真实 PostgreSQL 覆盖列表隔离、越权拒绝和事务回滚
- 明确不做：没有实际 Agent 工具需求的普通 Trip CRUD 页面

### A15 文件、协作与工程化 — 后续

- 附件上传、WebSocket 协作、性能、缓存、部署和可选 SSR。
- AI 标题作为独立能力实现：Conversation 创建时先根据传入的首条 message 生成确定性标题，后续通过独立接口生成和更新标题。
- 这些能力不得阻塞 Agent 核心主线。

## 下一步

下一步进入 G5.1：把 primary/fallback `ChatRuntime` 接入 FastAPI lifespan 和依赖注入，验证启动失败回滚与逆序关闭；随后再建立 `/api/v1/conversations` JSON API，把 Graph 结果接入 Conversation ownership、lease、AgentRun Trace、Message 持久化和事务边界。

后续顺序：

1. A6：单轮非流式 Chat 端到端闭环 — ✓
2. A7.1：Conversation / Message 持久化模型 — ✓
3. A7.2：Conversation 列表与消息读取 API — ✓
4. A7.3：Conversation 创建 API — ✓
5. A7.4：前端真实会话列表、New Chat 与历史加载 — ✓
6. A7.5：发送消息与服务端上下文组装
7. A8：SSE 学习级最小切片 — ✓
8. A7.6：Conversation 并发发送串行化 — ✓
9. A9.0：LLM 基础校验 — ✓
10. A9.1：ToolCall / ToolResult 契约与天气 happy path — ✓
11. A9.2：非法参数与工具故障 — ✓
12. A9.3：Prompt Injection 与 groundedness — ✓
13. A10：Agent Loop、限额、Trace、MCP 与 Eval — ✓（A10.1—A10.8）
14. A10.8：固定 Agent Eval 回归集 — ✓
15. G1：真实需求提取 Graph — ✓
16. G2：确定性需求门禁与澄清 — ✓
17. G3：可信需求后的基础行程生成与条件路由 — ✓
18. G4：确定性计划校验与有限修复 — ✓
19. G4.5.1：LangChain 基础 LLM 接口与 DeepSeek — ✓
20. G4.5.2：ToolCall 与结构化输出 — ✓
21. G4.5.3：流式事件与取消 — ✓
22. G4.5.4：DeepSeek/GLM 与运行时工程化 — ✓
23. G5：`/api/v1` Conversation JSON API 与 Graph 持久化 — 下一步
24. A10.9—A10.11：用户级凭证、MCP OAuth 与 Run 暂停恢复 — 暂停
25. A10.12：用户自定义 MCP 与 SSRF 防护 — 暂停
26. A7.4.1：Runtime 一致性收尾 — 暂缓
27. UI-1：Design Tokens 与可访问性基线 — ✓
28. UI-2：响应式 App Shell 与移动导航 — 暂缓，LangGraph 主线后恢复
29. A11：RAG 知识检索工具
30. A12：Conversation 历史治理与高级压缩
31. A13：长期记忆工具
32. A14：Trip 权限、私有知识与写入工具
33. A15：文件、协作与工程化

Agent 核心能力不延后到文件上传和协作功能之后。每个 G/A 步骤在开始前由 /tutor 补充具体目标、验收和证据要求；验收通过后才更新为完成。

测试环境：GitHub Actions 已覆盖前端 lint/unit/build 与后端 Ruff/migration/pytest；后续补 e2e、真实外部服务 smoke 与 eval 的分层依赖。生产数据库永远不参与测试。

准备：A7.4 后续优化先统一前后端分页响应，再引入跨重试稳定的幂等键与直接缓存更新；移动端导航放在独立步骤。
