---
name: agent-review
description: 对 Travel Copilot 做端到端 Agent Engineering Review，覆盖架构、Runtime、Tools、MCP、RAG、Memory、Evaluation、安全和 Python 后端。用户说 Agent review、审查 Agent 设计或整体 review 时使用。
---
# Agent Engineering Review

## 开始前必须读取
读取 AGENTS.md、docs/architecture.md、PROGRESS.md、本次 diff（若为 PR review）及相关实现和测试。再读取与本次范围相关的专项 canonical skill。以当前代码和当前学习阶段为准。

## 审查模式
- Diff：只报告本次变更引入或暴露、可归因的问题。
- Module：审查指定模块的契约、依赖、错误边界和测试。
- System：沿真实请求链路审查跨模块数据流、生命周期和失败恢复。
- Design：审查提案，明确区分事实、假设和建议。
用户未指定时选择最小充分范围，不擅自扩大成全仓库重构。

## 审查维度
1. Agent architecture：职责边界、状态所有权、调用方向、扩展点和复杂度。
2. LLM/provider：供应商隔离、请求/响应契约、超时、重试、usage 和错误映射。
3. Runtime/loop：状态机、终止条件、步骤/时间/token 预算、取消和并发。
4. Tool system：Schema、allowlist、参数验证、执行隔离、副作用和错误结果。
5. MCP：发现、筛选、分页、命名冲突、权限、传输和资源生命周期。
6. Context/RAG：数据来源、检索、过滤、排序、预算、引用和注入边界。
7. Memory：用户隔离、写入策略、过期/纠错/删除、隐私和检索。
8. Evaluation/observability：任务级评测、trace、指标、成本和回归。
9. Security/privacy：身份、资源所有权、Prompt Injection、工具越权、秘密和日志。
10. Backend reliability：async cancellation、数据库事务、连接生命周期、SSE 和 API contract。

## Travel 项目不变量
- 当前架构是 modular monolith；没有证据不要建议拆微服务或引入新基础设施。
- HTTP route 负责协议，service 负责业务；LLM provider 通过应用契约隔离。
- 服务端是身份、资源所有权、会话历史和模型上下文的权威来源。
- 保持最小、向后兼容的改动；review 中不顺手重构。
- AgentRun/ToolCall 的状态、trace 和持久化遵循 docs/architecture.md。
- 不把未来规划当成当前缺陷。尚未实现的 MCP/RAG/Memory/eval 能力应标注为未来阶段；只有 PR 声称交付它们时才按缺陷判断。

## 证据与严重级别
每条 finding 必须包含严重级别、文件/行号、触发条件、执行路径、实际影响、最小修复方向和测试证据。
- P0：严重可利用安全问题、跨用户数据泄露、数据损坏或大范围生产中断。
- P1：核心流程错误、权限绕过、运行状态无法收敛或重大资源泄漏。
- P2：有明确用户影响的重要边界/失败路径缺陷。
- P3：轻微但有证据且可执行的问题，通常省略。
只报告可复现或可从代码路径严格推导的问题。假设要明确标注；证据不足则列为待确认，不要写成确定缺陷。避免重复根因。

## 输出
1. 总体判断：范围、架构匹配度、风险概况。
2. Findings：按 P0→P3 排序；没有则明确写 No actionable findings。
3. Validation gaps：测试/运行证据缺口，与确认缺陷分开。
4. Strengths/trade-offs：最多 3 条。
5. Next actions：最多 3 项，按优先级排序。
默认只读，不修改代码、不提交、不批准或合并 PR。用户明确要求修复时，先确认修复范围。
