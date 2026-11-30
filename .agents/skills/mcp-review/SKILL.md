---
name: mcp-review
description: 审查 MCP Client/Server 接入、工具发现、分页、筛选、权限映射、stdio/HTTP 传输和资源生命周期。实现或讨论 MCP 时使用。
---
# MCP Review

先检查仓库是否已有 MCP 实现。若尚未实现，本 Skill 仅用于设计评审，不能把缺少 MCP 当成当前缺陷。不要假定远端 Server 的工具清单、可信度或可用性。

Discovery/catalog：
- list_tools 分页有最大页数、最大工具数和终止条件；检测重复 cursor、空页和异常响应。
- 不默认把所有远端工具描述塞给 LLM；区分发现、索引/筛选、授权和最终暴露。
- 工具筛选可解释、可观测；检索相似度不能代替权限。
- 远程工具名映射为稳定 public name，防止跨 server 冲突、覆盖和调用歧义。
- 处理描述/schema 缺失、过大、非法、版本变化和 Server 动态更新。

Authorization/trust：
- allowed_tools 是服务端 allowlist；新发现工具不能自动扩大权限。
- Server identity、用户/租户授权、工具级授权与检索候选集分开。
- Server、工具描述和工具结果都是不可信输入；检查 Prompt Injection 和数据外泄。
- 高风险工具按需增加显式确认、范围限制、审计和最小权限。
- “工具可发现”不等于“当前用户可执行”。

Transport/lifecycle：
- stdio command/args 来自可信配置，不能由用户消息拼接 shell 命令。
- 检查连接、初始化、list_tools、call_tool、关闭的生命周期和异常清理。
- timeout 覆盖连接和调用；取消时关闭 session、stream 和子进程。
- HTTP transport 检查认证、TLS、Origin/网络边界、重定向和 SSRF。
- 对 Server 不可用、协议不兼容、部分工具失败定义隔离策略。

Adapter：
- 远端 schema 转换为应用 ToolDefinition 时验证；执行前再次校验参数。
- 远端结果映射为 ToolResult 时限制大小并保留 source/observed_at。
- 错误码稳定，不泄露远端堆栈；SDK 类型不泄漏到 Agent 核心层。

必测：分页上限、重复工具名、非法 schema、allowlist 拒绝、动态变化、连接失败、调用 timeout、取消清理、恶意描述/结果和跨用户权限。

输出 discovery→filter→authorize→adapt→execute 流程；明确候选筛选与真正授权的区别。
