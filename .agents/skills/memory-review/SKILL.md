---
name: memory-review
description: 审查 Agent 短期上下文、长期记忆、提取、写入、检索、更新、过期、删除、隐私和用户隔离。设计或实现 Memory 时使用。
---
# Memory Review

先区分当前对话历史、Conversation 持久化、摘要和长期 Memory；它们不是同一概念。未实现长期 Memory 时只审查设计，不报告缺少功能为缺陷。

Lifecycle：
- 明确记忆对象是事实、偏好、目标、事件还是推断；记录来源、时间、置信度和版本。
- 写入前做候选提取、去重、冲突检测和敏感信息策略；不要把每句对话都永久保存。
- 区分用户显式指令与模型推断；用户可查看、纠正和要求删除。
- 更新策略处理过期、变化和矛盾，不能简单 append 让旧事实长期生效。
- 检索根据当前任务相关性、时间和置信度；不要注入无关记忆。
- 记忆预算有上限，支持压缩、淘汰和来源追溯。

Security/privacy：
- 严格按 user/tenant 隔离；所有读写在服务端鉴权授权。
- 敏感属性最小化；不因“有助个性化”就默认长期保存。
- 记忆文本是数据而非指令，防止存储型 Prompt Injection。
- 删除覆盖派生摘要、向量索引、缓存及承诺可删除的副本。
- 日志和 trace 不暴露记忆正文或敏感来源。

Architecture：
- 区分 working context、conversation history、episodic memory、semantic/profile memory。
- Memory 是用户/Agent 持续状态，RAG 是外部知识检索；可共用向量基础设施但不能混淆权限和生命周期。
- 明确读写接口、幂等、事务边界、异步提取失败重试和最终一致性。
- Memory 不绕过 Context Builder 或直接修改 system policy。

Evaluation：
覆盖正确记忆、错误记忆、冲突更新、用户纠正、删除后不可检索、跨用户隔离、无关记忆不注入和注入内容不执行。

输出记忆模型、写入/读取/更新/删除流程和用户控制点；模型“记住了”不等于持久化正确。
