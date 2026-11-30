---
name: agent-architecture-review
description: 审查 Agent 系统架构、模块职责、数据流、状态所有权和扩展边界。讨论 Runtime 设计或模块拆分时使用。
---
# Agent Architecture Review

先读 AGENTS.md、docs/architecture.md、PROGRESS.md，再沿目标功能实际代码追踪调用链。

检查：
- 分层：API/router、service/use case、Agent orchestrator、Provider adapter、Tool adapter、repository/DB 是否各司其职。
- 依赖方向：业务核心是否依赖具体供应商 SDK、MCP SDK、HTTP 框架或数据库细节。
- 契约：LLM Request/Response、ToolCall/ToolResult、Run 状态是否是明确、稳定、可测试的应用契约。
- 状态所有权：Conversation、Message、AgentRun、ToolCall、ToolRegistry 的状态由谁创建、更新和终结。
- 请求生命周期：入口、上下文组装、模型决策、工具执行、最终持久化、事件输出、异常映射是否闭环。
- 并发：同一会话并发 run、lease/fencing、迟到写入、重复提交和取消竞态。
- 可扩展性：增加 Provider/Tool/MCP Server/Retriever/Memory backend 是否需要修改核心循环。
- 复杂度：抽象是否解决已出现的问题；避免为未来假设提前建设插件平台、微服务或通用工作流引擎。
- 可测试性：核心决策能否用 fake provider/tool/retriever 和 deterministic fixtures 验证。

Travel 重点：
- Provider 边界与 Orchestrator 分离；供应商原始响应不能泄漏到业务层。
- Conversation Service 拥有会话上下文、所有权和消息持久化；Orchestrator 负责有界决策循环。
- ToolRegistry 是服务端能力边界，模型提议不等于授权。
- AgentRun 是一次执行的生命周期与诊断实体，不是第二份 Message 历史。
- SSE 是传输层事件协议，不应反向决定 Runtime 的领域状态。
- 模块化单体优先；只有出现独立扩缩容、隔离或团队边界证据才讨论服务拆分。

输出当前架构图（纯文本即可）、职责边界判断、具体耦合/状态风险和最小演进路径。区分必须修复与未来可演进，不以理想架构否定 MVP。
