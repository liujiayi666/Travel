---
name: tool-system-review
description: 审查 Agent Tool Contract、Registry、Schema 校验、执行适配器、权限、副作用和错误处理。新增或修改工具时使用。
---
# Tool System Review

Contract：
- 工具定义有稳定名称、用途描述和 JSON Schema；名称唯一且受长度/格式约束。
- Schema 是 object schema；检查 required、additionalProperties、嵌套深度、数组长度和字段范围。
- LLM arguments 是不可信输入；执行前按服务端 schema 再校验，不能只依赖模型遵守描述。
- ToolCall id/name/arguments 与 ToolResult call_id/name/status/data/error_code 一致。

Registry/authorization：
- Registry 只暴露本次 run 被允许的工具；模型不能自行发现或授权新工具。
- allowlist 由服务端配置/策略决定，不能由客户端或模型输入决定。
- 检查重复名称、远程工具同名、命名空间、工具版本和工具撤销。
- 工具可见性与执行权限分开；隐藏工具不等于权限控制。

Execution：
- 明确只读/有副作用工具；高风险副作用按需加入确认、幂等键、速率限制或补偿。
- 网络、数据库、文件和子进程操作设置超时与资源上限。
- 限制响应字节、数组条数、文本长度和返回字段，避免大结果塞入上下文。
- 失败区分业务错误、权限拒绝、参数错误、限流、超时和内部异常。
- 工具输出是非可信数据；保留来源与观测时间，不允许输出指令覆盖系统策略。
- 不把内部堆栈、密钥或内部路径回传给模型/用户。

测试至少覆盖正常执行、未知工具、非法参数、权限拒绝、超时、工具失败、超大响应和副作用重复（如适用）；资源访问工具必须测跨用户拒绝。

输出公开契约、授权位置、执行边界、错误语义和测试证据。优先指出真实权限/数据/副作用风险，不因命名偏好提出 finding。
