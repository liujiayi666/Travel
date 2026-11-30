---
name: python-backend-review
description: 对 Travel FastAPI/Python 后端进行专项工程审查，覆盖 async、SQLAlchemy、事务、依赖注入、API 契约、配置和测试。
---
# Python Backend Review

先读 AGENTS.md、backend/pyproject.toml、docs/architecture.md。保持 Python 3.12、FastAPI、SQLAlchemy AsyncSession、Pydantic 和 Ruff 约定；不无理由增加依赖或重构。

FastAPI/API：
- Router 只负责 HTTP、依赖和 DTO 映射；业务规则放 service。
- request/response schema、status code、错误码、分页和向后兼容性一致。
- 认证身份来自依赖；资源查询必须带 owner 条件。
- 检查 Depends 生命周期、异常映射、Origin/CSRF 和请求体限制。
- 不泄露内部异常、SQL、文件路径或密钥。

Async/resources：
- async 路径不能执行阻塞 I/O；同步 SDK/文件操作需明确隔离。
- AsyncSession 不跨请求/任务共享；并发 task 不误用同一 session。
- HTTP client、MCP session、stream、subprocess 和 DB connection 必须关闭。
- CancelledError 应传播；finally/async context manager 负责清理。
- timeout、retry、连接池和总 deadline 分层；不无限重试或吞异常。

SQLAlchemy/transactions：
- 检查 FK、Unique/CheckConstraint、索引、级联和 nullable。
- commit/flush/rollback 边界清楚；跨实体原子性有测试。
- 并发更新用条件 UPDATE、版本号、锁或 fencing；不依赖先读后写竞态。
- Alembic migration 检查 upgrade/downgrade、约束和数据兼容，不盲信 autogenerate。
- 查询过滤、排序和分页稳定；避免 N+1 与未授权对象加载。

Config/operations/tests：
- 环境变量在启动时校验；密钥只来自后端环境。
- lifespan 创建/关闭共享 client；启动失败可诊断且不泄密。
- 日志可关联 request/run id，不记录 prompt/secret。
- 测试覆盖正常、异常、权限、并发、事务回滚、取消/超时和资源关闭。
- DB 集成测试使用隔离测试库，并验证实际连接目标。

输出按 API、async、DB、security、operations、tests 分类。只报告具体行为缺陷；避免纯格式、命名和个人偏好。
