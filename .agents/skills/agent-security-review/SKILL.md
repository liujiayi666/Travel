---
name: agent-security-review
description: 专项审查 LLM/Agent/MCP/RAG/Memory 安全与隐私边界，包括 Prompt Injection、工具越权、跨用户访问、秘密泄露和 SSRF。
---
# Agent Security Review

先识别资产、攻击者、入口、信任边界和影响范围。考虑匿名用户、已登录恶意用户、恶意网页/文档、恶意 MCP Server、被污染的 Tool/RAG/Memory 内容和供应商异常响应。

Identity/authorization：
- user_id 来自服务端认证上下文；不信任请求体、Prompt、模型输出或前端身份。
- Conversation、Run、Memory、Document、Trip 和 Tool resource 查询都检查 owner/tenant。
- 隐藏 UI、工具名不可见或 Prompt 声明不可访问都不是授权。
- 高风险工具按用户、资源、操作范围授权，必要时二次确认。
- 检查 IDOR、跨租户缓存键和后台任务缺少 owner context。

Prompt injection/trust：
- 用户消息、网页、文件、检索 chunk、工具描述/结果和 Memory 都是不可信数据。
- 指令与数据分隔；外部内容不能覆盖 system policy 或工具权限。
- 模型生成的 URL、SQL、shell、文件路径或工具名不能未经验证直接执行。
- 输出做 schema/allowlist 验证；拒绝未知工具和额外参数。
- 检查间接注入：检索文档、网页、MCP description 和历史记忆。

Tool/MCP：
- 最小权限、服务端 allowlist、参数校验、超时、响应大小限制和审计。
- stdio command/args 来自静态可信配置；禁止 shell 拼接。
- HTTP MCP/URL fetch 检查 SSRF、DNS rebinding、私网/loopback/link-local、重定向和凭据转发。
- 防止调用循环、资源耗尽、重复副作用和工具结果污染上下文。

RAG/Memory：
- 检索前做 ACL/tenant filter；不能仅靠 Prompt 排除未授权内容。
- 文件解析限制类型、大小、路径和资源；检索内容作为不可信输入。
- Memory 按用户隔离，防止跨用户召回和存储型注入；删除与索引/缓存一致。

Secrets/operations：
- API Key、Session token、Cookie、密码不进入前端、日志、trace、异常消息和测试快照。
- 敏感内容最小化、脱敏、保留期限和访问控制。
- 检查 CORS/Origin/CSRF、认证 cookie、rate limit、请求体大小和滥用成本。
- 检查依赖、供应商 endpoint、TLS、代理配置和 debug mode。

输出 threat model，再按 P0-P3 报告可利用路径。每条 finding 写攻击前提、步骤、影响、证据和最小缓解；理论可能与代码真实可达路径分开。
