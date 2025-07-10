# SmartBrief - 功能待办列表 (TODO)

这是一个用于跟踪未来功能开发和改进的列表。

---

## [ ] 1. 新闻语义去重 (Semantic Deduplication)

- **状态**: 未开始
- **优先级**: 高

### 当前问题

目前系统仅通过文章的URL进行去重。这无法处理不同新闻源对同一核心事件的报道（例如，多家媒体同时报道“美联储加息”）。这会导致最终的简报中包含大量内容相似的重复信息，降低了简报的信噪比和用户的阅读体验。

### 推荐方案

采用**基于向量嵌入（Vector Embeddings）的语义相似度检测**。这是目前最可靠、最专业的技术方案，能够在理解语义的层面上对新闻进行去重。

#### 工作原理

1.  **生成向量**: 在处理每篇文章时，调用一个文本嵌入模型（Embedding Model），将文章的标题和摘要转换成一个能代表其核心语义的数学向量。
2.  **存储向量**: 在数据库的`articles`表中新增一列，用于存储这个向量。
3.  **相似度比对**: 当一篇新文章进入处理流程时，首先生成其向量，然后将其与数据库中近期（如过去24小时内）所有文章的向量进行余弦相似度（Cosine Similarity）计算。
4.  **判断与过滤**: 如果新文章与某篇旧文章的向量相似度得分超过一个预设的高阈值（例如 `0.95`），则判定其为语义重复的新闻，并将其过滤，不再处理和推送。

### 实现步骤

1.  **修改 `config.yaml`**:
    -   在 `openai` 配置下增加一个 `embedding_model` 字段，用于指定嵌入模型的名称。

2.  **修改 `database.py`**:
    -   在 `articles` 表的 `CREATE TABLE` 语句中增加一个新字段，例如 `embedding TEXT`，用于存储文章向量的JSON字符串格式。
    -   更新 `save_article` 方法以支持写入向量数据。
    -   创建一个新方法，例如 `get_recent_articles_with_embeddings(hours: int) -> List[Dict]`，用于获取近期文章的链接和向量。

3.  **修改 `llm_processor.py`**:
    -   增加一个新的方法，例如 `generate_embedding(text: str) -> List[float]`，该方法接收文本并调用嵌入模型API返回向量。

4.  **修改 `main.py`**:
    -   在 `process_new_articles_task` 的主循环中，为新文章生成向量后，增加核心去重逻辑：
        -   调用 `db.get_recent_articles_with_embeddings()` 获取近期文章的向量。
        -   进行余弦相似度计算（可能需要引入 `numpy` 或 `scipy` 库）。
        -   如果相似度高于阈值，则 `logger.info("发现语义重复文章，已过滤。")` 并跳过该文章的处理。
        -   如果不是重复文章，则在调用 `save_article` 时将新生成的向量一并存入数据库。

---

## [ ] 2. Token 使用与成本统计

- **状态**: 未开始
- **优先级**: 中

### 当前问题

当前应用无法跟踪每次调用大模型API时的token消耗量。这使得我们难以评估和优化运行成本，也无法预估长期的花费。

### 推荐方案

利用OpenAI API返回结果中包含的`usage`对象，记录每次调用的输入（prompt_tokens）和输出（completion_tokens）消耗，并将这些信息持久化，以便进行后续分析。

### 实现步骤

1.  **修改 `database.py`**:
    -   在`articles`表中增加两列：`prompt_tokens INT` 和 `completion_tokens INT`，用于记录处理单篇文章时的token消耗。
    -   创建一个新的表，例如 `usage_stats`，包含 `id`, `task_type`, `prompt_tokens`, `completion_tokens`, `cost`, `created_at` 等字段。`task_type` 可以是 'article_processing' 或 'briefing_analysis'。

2.  **修改 `llm_processor.py`**:
    -   修改 `process_single_article` 和 `generate_briefing_analysis` 方法，使其不再仅仅返回处理结果，而是返回一个包含两部分的元组：`(result, usage_data)`。
    -   `usage_data` 是从API响应的 `usage` 对象中提取的字典，例如 `{'prompt_tokens': 120, 'completion_tokens': 350}`。

3.  **修改 `main.py`**:
    -   在 `process_new_articles_task` 中，当接收到 `llm_processor` 返回的结果和 `usage_data` 后，在调用 `db.save_article` 时将token信息一并存入`articles`表。
    -   同时，向 `usage_stats` 表中插入一条新的记录，标记任务类型和token消耗。
    -   在 `generate_and_send_briefing_task` 中执行类似的操作，将简报分析的token消耗存入 `usage_stats` 表。

4.  **（可选）增加成本估算模块**:
    -   在 `config.yaml` 中增加一个 `costs` 配置项，用于定义不同模型的每百万输入/输出token的价格。
    -   在 `main.py` 或一个新模块中，根据 `usage_stats` 表中的数据和配置的价格，定期计算并输出（例如，在每次简报中附上）当日或本周的预估花费。
