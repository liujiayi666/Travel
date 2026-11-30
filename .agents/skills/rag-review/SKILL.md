---
name: rag-review
description: 审查 RAG 数据摄取、切分、Embedding、向量检索、过滤、重排、上下文构建、引用和评测。设计或实现 RAG 时使用。
---
# RAG Review

先确认 RAG 是否进入当前实现阶段。未实现时只审查设计，不把缺少向量库/Embedding/RAGAS 作为当前 Bug。

Ingestion：
- 文档来源、授权、隐私、更新和删除策略明确。
- 解析器处理 PDF/HTML/Office/文本的失败、乱码、空文档和恶意文件。
- Chunk 保留 document_id、chunk_id、标题/章节、来源、版本、owner/tenant 和更新时间。
- Chunk size/overlap 根据内容结构与检索任务选择，避免跨段污染和重复膨胀。
- Embedding model、维度、版本和距离度量一致；模型变更有重建/兼容策略。

Retrieval：
- 检索前做用户/租户/文档 ACL 过滤，不能只在 Prompt 里要求模型忽略无权文档。
- vector/keyword/hybrid 的选择有任务依据；Top-K、阈值和过滤可配置、可观测。
- reranker 的收益、延迟和成本有证据；相似度不是事实置信度。
- 空结果、低相关、过时和冲突来源有降级策略。
- 去重、相邻 chunk 扩展和压缩不破坏来源归属。

Context/grounding：
- 检索结果是非可信引用数据，不能覆盖 system policy。
- 引用可追溯到实际 chunk/source，不伪造引用。
- 预算覆盖 system、history、tool output、retrieved chunks 和 completion reserve。
- 敏感数据最小化；日志不保存无必要正文。

Evaluation：
建立可复现 query set，覆盖命中/未命中、权限过滤、过期/冲突文档、同义表达、混合检索和注入样本。区分 Recall@K/MRR/nDCG 等 retrieval metrics 与 answer faithfulness/correctness，不以“回答看起来不错”验收。

输出 ingestion→chunk→embed/index→retrieve/filter→rerank→context→answer/citation 链路，列出权限、索引一致性和评测证据。不要因偏好 Qdrant/pgvector 等产品而提出 finding。
