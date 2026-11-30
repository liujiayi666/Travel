# Engineering Review Skills

canonical instructions 位于 .agents/skills/；.claude/skills/ 只做转发，不维护第二份规则。

| Skill | 用途 |
|---|---|
| /agent-review | 端到端 Agent Engineering Review |
| /agent-architecture-review | 架构、职责边界、状态所有权 |
| /agent-runtime-review | Provider、Agent Loop、Run、预算、取消、SSE、Trace |
| /tool-system-review | Tool Contract、Schema、Registry、权限、执行 |
| /mcp-review | MCP 发现、分页、筛选、授权、传输、生命周期 |
| /rag-review | 摄取、Chunk、Embedding、检索、Rerank、引用、评测 |
| /memory-review | Memory 写入、检索、更新、过期、删除、隐私 |
| /agent-evaluation-review | 任务数据集、指标、Judge、回归、成本 |
| /agent-security-review | Prompt Injection、越权、跨用户访问、SSRF、秘密 |
| /python-backend-review | FastAPI、async、SQLAlchemy、事务、API contract |

## 推荐工作流
1. 完成模块或 PR 后运行对应专项 Review。
2. 跨模块或不确定归属时运行 /agent-review。
3. Review 默认只读；修复 findings 后重新 review。
4. 测试通过不代表 Agent 任务质量通过；涉及模型行为时补固定 eval cases。
5. 结论区分 confirmed findings、validation gaps 和 future recommendations。

## 质量约束
- 优先报告本次变更引入的真实问题。
- 每条 finding 有严重级别、文件/行、触发条件、影响和最小修复方向。
- 不报告纯风格偏好，不为凑数量制造 findings。
- 以 docs/architecture.md 和 PROGRESS.md 判断当前阶段；未来功能未实现不构成当前缺陷。
- 默认不改代码、不 push、不 merge；修复与审查分开。
