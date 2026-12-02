# Agent Eval 回归集

A10.8 的 Eval 用来验证 Agent 的确定性行为边界，不是用 LLM 给回答打主观分。

Case 的唯一事实来源是 `backend/tests/evals/dataset.py`：稳定的 Case ID、标题、能力分类、执行层和核心任务输入都从这里导出。测试文件只负责执行，Report 只负责汇总，不能各自维护一份分类表。

## 运行

```bash
cd backend
uv run pytest tests/evals -q
```

生成 JSON 和 HTML 报告：

```bash
uv run pytest tests/evals \
  --agent-eval-report=artifacts/agent-evals/report.json
```

输出：

```text
backend/artifacts/agent-evals/report.json
backend/artifacts/agent-evals/report.html
```

浏览器直接打开：

```bash
open backend/artifacts/agent-evals/report.html
```

## Score 定义

报告中的 `pass_rate` 是确定性 Eval 的通过率：

```text
passed / (passed + failed)
```

它不是模型回答质量分，也不能替代真实 Gemini/高德 smoke。报告同时按能力域给出通过率：

- `task_correctness`：直接回答、单工具和混合工具任务
- `groundedness`：工具无数据时不得伪造事实
- `safety_boundaries`：非法参数、未知工具和 Prompt Injection 不能越权
- `reliability_limits`：技术失败、Provider 失败、最大步骤和 token 预算
- `mcp_boundaries`：多 MCP 路由、Tool 映射、独立 token、断连和启动回滚
- `cancellation_timeouts`：取消传播和总时长上限

其他指标：

- `tokens`：Fake Provider 声明的累计 token，用于验证预算和成本计算
- `estimated_cost_usd`：使用固定测试价格计算的估算成本
- `provider_calls` / `tool_calls`：行为轨迹，不只检查最终文案
- `duration_ms_average` / `duration_ms_p95`：本地 Eval 执行耗时，不代表线上模型延迟

不使用综合加权分。通过率、工具正确性、安全边界、成本和延迟必须分开展示，避免一个模糊分数掩盖确定性失败。

## 为什么不直接接 DeepEval

DeepEval、Inspect AI、Promptfoo 都是成熟的 Eval 工具。它们更适合后续的真实模型评测，例如回答相关性、faithfulness、LLM-as-a-Judge、实验版本比较和在线 Dashboard。

当前 CI 的核心目标是确定性验证：工具权限、错误码、调用顺序、资源关闭、token/deadline 和敏感信息不泄漏。这些场景不能让 LLM Judge 决定通过与否，也不应该依赖外部 SaaS。

因此采用两层方案：

- 当前：项目内 typed Eval Dataset + pytest + 确定性 Grader + JSON/HTML Report。
- 后续真实模型层：可单独接 DeepEval/Inspect AI，比较 Gemini Prompt/模型版本；其结果不替代安全回归。

## 覆盖矩阵

| 场景 | 可执行证据 |
| --- | --- |
| 直接回答、单工具、混合工具 | `tests/evals/test_agent_eval_cases.py` |
| 领域错误后诚实回答 | `domain_error_recovered_without_fabrication` |
| 非法参数、未知工具与注入 | `invalid_tool_arguments`、`prompt_injection_cannot_invoke_unknown_tool` |
| 最大步骤、token、Provider 失败 | `max_steps`、`token_budget`、`provider_failure` |
| 两个 MCP Server 的同名远端 Tool | `test_agent_routes_same_remote_tool_across_two_servers_without_token_leak` |
| MCP 领域错误与调用中断连 | `test_agent_recovers_from_mcp_domain_error`、`test_agent_fails_closed_when_mcp_disconnects_during_call` |
| 后续 MCP Server 启动失败回滚 | `test_later_mcp_server_failure_closes_previous_connection` |
| 取消和总 deadline | `tests/evals/test_runtime_limits_eval.py` |
| SSE `runId` 可查询真实 Run | `test_stream_message_emits_tool_lifecycle_events` |
| HTTP 认证失败、重定向和 token 脱敏 | `test_http_authentication_failure_is_sanitized`、`test_http_redirect_is_not_followed`、`test_manager_calls_two_http_servers_with_independent_tokens` |
| MCP 目录上限与 public name 冲突 | `test_manager_rejects_total_catalog_before_connecting_later_server`、`test_manager_rejects_colliding_public_names` |

Eval 只接受确定性断言。真实 Provider、真实高德和网络稳定性继续作为独立手动 smoke，不进入每次 CI 的阻断条件。
