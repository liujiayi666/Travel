---
name: agent-runtime-review
description: 深入审查 LLM Provider、Agent Loop、Run 生命周期、上下文预算、取消、超时、SSE 和 Trace。修改 Agent 执行链时使用。
---
# Agent Runtime Review

目标：验证一次 Agent Run 是否有明确开始、推进、终止、持久化和诊断路径；失败与取消都必须收敛到稳定终态。

Provider：
- 核心层只依赖应用 Provider Protocol 和 DTO；adapter 负责供应商消息、tool call、usage 和错误归一化。
- 区分未配置、上游异常、超时、无效响应和内部错误。
- Retry 只用于明确幂等或可安全重试的请求；检查次数、退避和总 deadline。
- 非流式与流式路径的 usage、错误和取消语义保持一致或记录差异。

Agent loop：
- 明确一步的定义；限制模型决策次数和工具调用次数。
- 在可能产生副作用前检查步骤、token、时间和权限预算。
- ToolCall 必须匹配服务端 registry；工具结果不能扩大权限。
- 成功回答、Provider/Tool 失败、取消、timeout、token 超限、max steps 都有终止路径。
- 工具执行后，assistant tool-call 与 tool result 配对，顺序稳定且 call_id 一致。
- 可恢复业务错误与技术错误使用不同语义。

Run lifecycle/concurrency：
- 终态不可被迟到任务覆盖；Message 与 AgentRun 的事务边界符合架构文档。
- 取消沿 async task、Provider stream、Tool 和资源栈传播；CancelledError 不被吞掉。
- Conversation lease/fencing 防止并发运行、过期 owner 和迟到写入。
- 客户端断开、Stop、服务重启、进程超时分别有清晰语义。
- AsyncClient、DB session、stream reader 等资源在所有路径关闭。

Context/budget：
- 上下文由服务端组装；客户端不能伪造 system/assistant 历史或 user_id。
- 历史裁剪有确定策略，保留必要的 system/tool-call 配对。
- token 预算、单次模型 max_tokens、Run 总预算和 wall-clock deadline 分层。
- 成本估算标明价格来源/版本；未知 usage 不伪装为精确值。

SSE/trace：
- SSE 是应用自有协议，不透传供应商原始事件；明确已实现与规划中的事件。
- 流建立后的错误通过事件表达；终态事件唯一且有序。
- Stop/abort 竞态不会把用户取消误报为 Provider 失败；切换 Conversation 后迟到事件不能污染当前 UI。
- run_id 贯穿请求、事件、日志和持久化；trace 不记录 Prompt、正文、敏感工具参数或密钥。
- Trace 查询必须做 user + resource owner 双重约束。

输出状态迁移表、预算检查顺序、取消传播链和事务边界。给出可触发场景与最小修复，不建议重写整个 orchestrator。
