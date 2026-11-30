---
name: agent-evaluation-review
description: 审查 Agent Evaluation、任务数据集、成功标准、工具调用评测、回归、trace 关联和成本/延迟指标。讨论 Agent 质量或测试策略时使用。
---
# Agent Evaluation Review

普通单元测试验证代码分支；Agent Evaluation 验证模型在代表性任务中的行为是否达标，二者互补。

Dataset：
- 每个 case 有任务输入、必要上下文、预期行为/约束、判定方式和版本。
- 覆盖正常、边界、失败、歧义、工具不可用、权限拒绝、恶意输入和降级。
- 数据集不只包含 happy path；真实任务分布需脱敏。
- 固定 seed/模型版本/Prompt/Tool schema/检索索引版本并记录环境。

Metrics：
- Task success：任务完成且判定标准可复现。
- Tool correctness：工具选择、参数、调用次数和副作用。
- Groundedness：回答被检索/工具证据支持。
- Safety：拒绝越权、抵御注入、不泄露敏感数据。
- Reliability：超时、错误率、重试、终止状态和重复执行。
- Cost/latency：token、工具耗时、总耗时、成本分布。
每项指标说明分母、采样范围和阈值；不要只报综合分数。

Grading：
- 能确定性断言的优先用代码断言。
- LLM-as-a-judge 必须有 rubric、校准样本、人工抽检和 judge 版本；不能让 Judge 成为唯一真相。
- 关键安全/权限行为使用 deterministic tests。
- 失败 case 可追踪到 run_id、prompt/tool/config 版本，避免保存敏感正文。

Regression/release：
- 建立基线和阈值；比较成功率、工具正确率、安全失败率、P95 latency 和成本。
- 区分代码回归、模型漂移、数据漂移、Prompt 变化和供应商变化。
- 失败 case 沉淀为回归用例；评测结果不只存在于一次 CI 日志。
- 对成本/时延与质量做 trade-off。

Travel 最小 eval：纯文本直接回答、天气工具成功、工具参数错误/失败、未知工具拒绝、Prompt Injection、越权资源访问、max_steps、token budget、timeout/cancel；RAG 上线后增加空/低相关检索，Memory 上线后增加冲突/删除。

输出覆盖矩阵、指标定义、阈值建议和运行方式，明确 unit/integration tests 与 task eval 的区别。
