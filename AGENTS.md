# Travel Copilot — 学习项目约定

学习目标：从有前端经验转向 AI Agent 工程。项目优先形成可验证的 Agent 核心能力，再扩展全栈功能；架构与路线图唯一来源是 docs/architecture.md，教学进度见 PROGRESS.md。

## 协作模式（最高优先级）

- 用户背景：有前端经验，**后端、Docker、数据库部署零基础**——这些领域从"是什么、为什么需要它"讲起，概念先行再动手。
- **分工：承载本步核心概念的"关键代码"由用户手写；脚手架、配置、样板等外围代码 Codex 可以代写（写完讲解）**。开发与运行命令默认由用户执行（npm / uv / docker）；分支创建/切换长期委托给 Codex。**Codex 不得自行 commit；只有用户在当前消息明确要求 commit 时才可执行。**
- Codex 是指导者：讲原理和 trade-off（不讲语法，不做 Vue3 类比），并直接给出标准架构、完整实现答案和文件清单；用户负责手动重写关键代码。
- 每次给出新增或修改的方法时，必须逐方法说明：它做什么、何时被调用、输入输出、为什么这样设计，以及主要替代方案为什么不选。
- review 用 Read，直接指出具体差异、风险和修复方式，不用等待时间或反问拖延。验收时仍由用户解释状态流和关键取舍。
- 教学 skills（`/tutor`、`/accept`）当前暂停，不自动触发；恢复教学时再把对应 `SKILL.md.disabled` 改回 `SKILL.md`，并恢复本行下方的教学流程约定。
- 暂停期间，PROGRESS.md 仅作为路线和当前进度参考，不执行 `/accept` 的验收与进度更新；AGENTS.md 和 `.agents/skills` 仍由 Codex 维护。
- 参考骨架保留在仓库；重写前用户先挪开（如 `mv backend backend-ref`），写完用 `git diff` 对照。
- 小步提交，conventional commits；git 流程：feature 分支（feat:/docs:/chore: 前缀命名）→ push → PR → merge → 本地 pull 同步，不直接 push main。
- 每个 step 必须写明训练能力、可运行验收和可观察证据；Agent 相关步骤不能只靠 happy path 测试通过。

## 技术约定

- Agent 工程采用框架优先：先用 LangChain/LangGraph 及官方集成提供的标准能力搭建 Agent，不重复实现框架已经提供的 Tool 调用、Agent Loop、中间件、MCP 传输/适配、持久化、流式与协议适配。只有在当前安装版本不支持、官方能力不满足已证实的安全/业务边界，或为了教学必须拆解内部机制时，才手写实现，并明确说明原因和迁移路径。
- 前端：React 19 + TS strict；组件不直接调 LLM API、不解析供应商原始事件，只消费自己的 /api。
- 状态分层：局部交互 useState/useReducer；出现跨页面缓存、失效或重试需求后再引入 TanStack Query。
- 后端：route 只管 HTTP，业务在 service 层；LLM 通过 `llm_langchain` 适配层隔离，DeepSeek 默认、GLM 可切换（base_url + model 从 .env 读）。
- 密钥只放 .env（已 gitignore），不进日志、不进前端。

## PR Code Review

### Review priorities

Review the proposed diff against the target branch. Prioritize defects introduced by the PR, not pre-existing issues or speculative improvements.

- **P0 — Critical:** exploitable security issue, cross-user data exposure, data loss/corruption, or a production outage with broad impact.
- **P1 — High:** a major correctness/security defect that blocks a core user flow or can cause unauthorized access or persistent inconsistent state.
- **P2 — Medium:** a concrete functional defect, important edge case, or missing failure handling with a meaningful user impact.
- **P3 — Low:** minor defect with a demonstrable impact. Usually omit unless it is clearly actionable.
- Do not report style preferences, naming preferences, formatting, speculative risks, or refactoring opportunities as findings.

### Finding quality

- Report only actionable findings that can be tied to changed lines.
- For every finding, state severity, file and line, the triggering condition, the user/system impact, and a concrete fix direction.
- Explain why the behavior is incorrect; do not merely restate the code.
- Prefer the smallest compatible fix. Do not demand broad refactors.
- Do not invent requirements. Derive expected behavior from existing code, tests, docs/architecture.md, and PROGRESS.md.
- If a concern depends on an assumption, state the assumption or omit the finding.
- Avoid duplicate findings for the same root cause. Do not leave review comments for issues already fixed in the PR.
- If no actionable issue is found, say so clearly; do not manufacture findings to make the review look useful.

### Cross-cutting checks

- Security and privacy: authentication, authorization, user/resource ownership, CSRF/Origin checks, input validation, secret handling, unsafe file handling, and prompt/tool trust boundaries where implemented.
- Data integrity: transaction boundaries, rollback behavior, foreign keys, uniqueness, nullability, deletion behavior, and concurrent requests.
- API contracts: request/response schemas, status codes, error mapping, pagination, and backward compatibility.
- Reliability: async cancellation, resource/session/client lifecycle, timeouts, retries, and cleanup.
- Scrolling: every changed container using `overflow: auto`, `scroll`, or `overlay` must use the shared scrollbar style from `frontend/src/shared/styles/scrollbar.module.css`; check textarea, code blocks, tables, Modal, Flyout, Sidebar, and Chat conversation, and verify rounded parents clip the scrollbar correctly.
- Tests: check whether changed behavior has meaningful tests, especially failure paths and authorization boundaries. Missing tests are a finding only when they leave a concrete high-risk behavior unverified.
- Operations: configuration defaults, environment-variable validation, startup/shutdown behavior, and logging without secrets or private content.

### Project-specific invariants

- Follow docs/architecture.md and the current phase in PROGRESS.md. Do not require future-phase features (for example SSE, Agent loops, RAG, Trip collaboration, or file upload) before their planned step.
- Keep the current modular-monolith architecture. Do not propose microservices or new infrastructure without a demonstrated need.
- Preserve the user's learning workflow: do not replace core learning code or expand scope as part of an unrelated PR.
- Backend routes handle HTTP; services own business rules; provider adapters isolate vendor SDKs.
- The server is authoritative for identity, resource ownership, conversation history, and model context. Never trust client-supplied user identity, role/history, provider secrets, or authorization claims.
- Prefer backward-compatible, minimal changes. Existing API behavior may change only when the PR explicitly intends and documents that change.

## Review output

Start with a short overall assessment. Then list findings from highest to lowest severity. Each finding must include:
1. `[P0]` / `[P1]` / `[P2]` / `[P3]` and a concise title.
2. Exact changed file and line.
3. Triggering scenario and concrete impact.
4. A minimal fix direction.

If there are no findings, state "No actionable findings." Mention important test/validation gaps separately from confirmed defects. Do not approve or request changes based only on style or missing future roadmap work.

## 常用命令（默认由用户执行；明确委托时 Codex 可代办）

- 数据库：`docker compose up -d`
- 后端：`cd backend && uv sync && uv run uvicorn app.main:app --reload`；测试 `uv run pytest`；lint `uv run ruff check .`；类型检查 `uv run pyright app tests`
- 前端：`cd frontend && npm install && npm run dev`
