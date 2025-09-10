# 项目任务清单 (Project TODO List) - v12 (AI能力跃迁版)

**核心理念：** 本计划是一份为个人开发者量身打造的、以专业工程实践为驱动的AI项目执行手册。所有技术选型都基于**低成本、易运维、高学习价值**的原则。此版本聚焦于两大核心任务：**实现与业界对齐的深度研究能力**，以及**提升应用在现代工作流中的集成度**。

---

## 第三象限：提升应用集成与使用体验 (Quadrant 3: Enhance Integration & UX)
*此象限关注于将项目的产出无缝对接到用户的日常工作中，提升信息的触达效率和交互体验。*

- [x] **任务3.1: 升级通知系统为办公软件机器人**
  - **目标**: 废弃传统的邮件通知，改为通过飞书（或类似办公软件）的机器人推送分析简报，使其更符合现代工作流，提升信息触达的即时性。
  - **简历价值**: 展示了将应用与现代企业工具集成的能力，体现了对Webhook、API和消息卡片等现代集成技术的熟练运用。
  - **具体步骤**:
    - [x] **步骤1: 创建机器人并获取Webhook**: 在飞书群聊中创建一个“自定义机器人”，获取其专属的Webhook URL。
    - [x] **步骤2: 改造配置**: 在 `config/config.yaml` 中，移除`smtp`配置，增加`feishu_webhook_url`配置项。
    - [x] **步骤3: 重构Notifier**: 修改 `uncocoon/notifier.py`，使其能够读取新的Webhook配置，并使用`requests`库向该URL发送POST请求。
    - [x] **步骤4: 设计并实现消息卡片**: 设计一个精美的JSON消息卡片模板，用于格式化每日简报，提升可读性和交互性（如增加“查看详情”按钮）。

---

## 第四象限：迈向主动洞察与AI技术长板#2 (Quadrant 4: Towards Proactive Insight & AI Technical Highlight #2)
*此象限是项目的核心AI能力升级，目标是构建一个能主动进行网络研究的“研究代理”，实现真正的知识增量。*

- [x] **任务4.0: (架构优化) LLMProcessor 内部重构为服务委托模式**
  - **目标**: 在不改变 `LLMProcessor` 对外接口的前提下，将其内部职责拆分为更小、更专业的服务模块，提升代码的可维护性、可扩展性和清晰度。
  - **简历价值**: 展示了执行复杂内部重构、应用外观模式（Facade Pattern）和提升代码质量的能力，同时不破坏现有依赖。
  - **具体步骤**:
    - [x] **步骤1: 创建 `uncocoon/llm_services/` 目录。**
    - [x] **步骤2: 迁移核心LLM客户端服务**: 创建 `uncocoon/llm_services/core_llm_client.py` 文件，并将 `LLMProcessor` 中关于 `openai.OpenAI` 客户端的初始化、`chat_completion` 和 `embedding_completion` 方法迁移过去。
    - [x] **步骤3: 迁移内容获取服务**: 创建 `uncocoon/llm_services/content_fetcher.py` 文件，并将 `_fetch_article_content` 方法迁移过去。
    - [~] **步骤4: (已跳过) 迁移Prompt加载服务**: 经讨论，决定暂时将Prompt加载逻辑保留在各自的Agent中，以保持简洁性。
    - [x] **步骤5: 迁移文章分析Agent**: 创建 `uncocoon/llm_services/article_agent.py` 文件，并将 `process_single_article` 方法迁移过去。
    - [x] **步骤6: 迁移简报生成Agent**: 创建 `uncocoon/llm_services/briefing_agent.py` 文件，并将 `generate_briefing_analysis` 方法迁移过去。
    - [x] **步骤7: 迁移趋势分析Agent**: 创建 `uncocoon/llm_services/trend_agent.py` 文件，并将 `get_trend_analysis_for_cluster` 和 `is_cluster_coherent` 方法迁移过去。
    - [x] **步骤8: 改造 `LLMProcessor` 为外观模式**: 修改 `LLMProcessor` 的 `__init__` 方法，使其实例化所有上述服务/Agent，并将其公共方法委托给这些内部实例。

- [ ] **任务4.1: (AI亮点#2) 实现基于Web搜索的深度研究代理 (V1.1)**
  - **目标**: 构建一个能模拟人类专家进行研究的智能代理。该代理能将一个模糊主题拆解为具体问题，主动进行Web搜索，并综合信息生成一份深度分析报告。
  - **简历价值**: **这直接对标了Google、Perplexity等业界顶级AI应用的“搜索生成”核心架构。** 它证明了您不仅能使用RAG，更有能力设计和编排复杂的多步Agent工作流，是AI工程能力的有力证明。
  - **具体步骤 (V1.1 简化版)**:
    - [ ] **步骤1: 规划(Planning)**: 创建 `_plan_research` 函数。它将接收用户主题，调用LLM（使用`prompt_agent_planning.txt`）将其拆解为一系列可搜索的子问题列表。
    - [ ] **步骤2: 搜索(Searching)**: 创建 `_execute_searches` 函数。它将为每个子问题调用 `google_web_search` 工具，并收集返回的链接和摘要。
    - [ ] **步骤3: 提取(Extraction)**: 创建 `_fetch_and_extract_content` 函数。此函数将实现“获取原始HTML -> 专业库提取”的最佳实践。它会筛选出Top 2的搜索结果URL，使用 `requests` 库获取HTML，然后利用 `trafilatura` 库从HTML中精准提取干净的正文内容。
    - [ ] **步骤4: 综合(Synthesis)**: 创建 `_synthesize_report` 函数。它将把原始主题、研究计划（子问题）和所有抓取到的网页内容打包成一个终极Prompt（使用`prompt_agent_synthesis.txt`），交给LLM生成最终的、带引用标记的报告。
    - [ ] **步骤5: 整合与服务**:
        - 在 `uncocoon/` 下创建 `deep_search_agent.py` 模块来组织上述函数。
        - 在 `uncocoon/api/server.py` 中创建一个新的API端点 `POST /api/v1/deep_report`，用于接收主题并触发整个代理流程。

---

## 第五象限：未来演进蓝图 (Quadrant 5: The TODO's TODO)
*此象限是项目的“技术债”和未来规划。我们清楚地知道当前架构的权衡与简化之处，并为未来的扩展预留了清晰的升级路径。*

- [ ] **任务5.1: 建立“未知趋势”发现与审查机制**
  - **目标**: 解决预定义分类带来的视野局限性。建立一个半自动化的工作流，用于发现、聚类和审查那些未能匹配任何现有分类的“孤儿”实体，从而让系统具备发现未知、新兴趋势的能力。
  - **具体步骤**:
    - [ ] **收集信号**: 将与所有预定义行业相似度低于阈值的“孤儿”实体存入专门的数据池。
    - [ ] **自动聚类**: 定期（如每周）对“孤儿实体池”中的向量进行无监督聚类（如DBSCAN）。
    - [ ] **AI辅助命名**: 利用LLM为新生成的聚类簇提供一个可读的、准确的主题名称。
    - [ ] **人工审查与晋升**: 设计一个简单的流程，让开发者可以审查这些“候选主题”，并一键将其“晋升”到核心行业列表中。