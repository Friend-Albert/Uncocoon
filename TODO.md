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
- [ ] **任务3.2: 调度队列引入评估**
  - **结论**: 目前 APScheduler + 单进程足以覆盖抓取/简报/清理任务，引入 Celery / Arq / Temporal 会显著增加部署与维护成本，因此先聚焦于梳理统一的作业描述与触发接口。
  - **下一步**:
    - [ ] 给每个核心任务补齐 CLI/HTTP 触发面，便于后续接入任意调度器；
    - [ ] 建立作业级监控（耗时/失败/重试）以收集真实瓶颈数据；
    - [ ] 仅当监控表明现有方案无法满足可靠性/可扩展性时，再重启任务队列选型。
- [ ] **任务3.3: 长连接与数据库内存治理**
  - **目标**: 让 SQLite/LanceDB 在长时间运行后仍保持稳定内存占用，通过连接重启、数据窗口管理和检索层优化防止再次 OOM。
  - **具体步骤**:
    - [x] 清理任务后重启 SQLite/LanceDB 连接，释放页缓存与 mmap；
    - [ ] 为 SQLite 设置 `PRAGMA cache_size` 上限，并记录实际页缓存命中/溢出情况；
    - [ ] 设定文章/向量保留窗口（如最近 N 天），归档或清理超期数据；
    - [ ] 优化 `HybridRetriever`：改为按需加载最近文档或分页查询，避免全量常驻。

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

- [ ] **任务4.1: (AI亮点#2) 实现基于多智能体协作的深度研究代理**
  - **目标**: 构建一个能模拟人类专家进行研究的智能代理。该代理能将一个模糊主题拆解为具体问题，智能地调度内部知识库和外部Web搜索，并综合信息生成一份深度分析报告。
  - **简历价值**: **这直接对标了业界顶级AI应用的“搜索生成”核心架构，特别是其多智能体协作和动态规划能力。** 它证明了您不仅能使用RAG，更有能力设计和编排复杂、鲁棒的多步Agent工作流，是AI工程能力的有力证明。
  - **具体步骤**:
    - **第一阶段：引入核心Agent框架**
      - **作用**: 为多智能体系统搭建基础骨架，引入Agent间通信机制和状态管理。
      - **任务 1.1：引入核心Agent基类**
        - **作用**: 提供 `Agent`、`Supervisor`、`Worker`、`Summary` 等核心角色的抽象定义。
        - **操作**: 将 `Deep Search MCP` 中 `agent/agent.py` (基类 `Agent`)、`agent/supervisor.py` (`Supervisor` 类)、`agent/worker.py` (`Worker` 类)、`agent/summary.py` (`Summary` 类) 的核心代码，复制到 `Uncocoon/uncocoon/agents/` 目录下。
        - **文件**：`Uncocoon/uncocoon/agents/base_agent.py`, `Uncocoon/uncocoon/agents/supervisor.py`, `Uncocoon/uncocoon/agents/worker.py`, `Uncocoon/uncocoon/agents/summary.py`
      - **任务 1.2：定义Agent间通信事件**
        - **作用**: 规范Agent之间以及Agent向外部（如前端）流式报告进展和结果的方式。
        - **操作**: 将 `Deep Search MCP` 中 `models/events.py` 定义的事件复制到 `Uncocoon/uncocoon/models/` 目录下。
        - **文件**：`Uncocoon/uncocoon/models/events.py`
      - **任务 1.3：适配状态管理**
        - **作用**: 确保Agent在执行过程中能够持久化和恢复其状态（如规划、中间结果），支持会话管理。
        - **操作**: 将 `Deep Search MCP` 中 `state/deep_search_state.py` 定义的 `DeepSearchState` 和 `GlobalState` 概念，复制到 `Uncocoon/uncocoon/state/` 目录下。
        - **文件**：`Uncocoon/uncocoon/state/deep_search_state.py`, `Uncocoon/uncocoon/state/global_state.py`
      - **任务 1.4：统一LLM调用接口**
        - **作用**: 确保所有新Agent能够统一、便捷地调用 `Uncocoon` 现有配置的LLM服务。
        - **操作**: 无需新建文件，确保新Agent使用 `Uncocoon/uncocoon/llm_services/core_llm_client.py` 中的 `CoreLLMClient`。

    - **第二阶段：实现核心Worker（专家）**
      - **作用**: 实现负责具体信息获取和内容生成的专业Agent。
      - **任务 2.1：实现“知识库专家”（Knowledge Base Worker）**
        - **作用**: 负责从 `Uncocoon` 内部的 `LanceDB` 知识库中检索相关信息。
        - **操作**: 创建 `Uncocoon/uncocoon/agents/workers/knowledge_base_worker.py`，封装对 `HybridRetriever.search()` 的调用。
        - **文件**：`Uncocoon/uncocoon/agents/workers/knowledge_base_worker.py`
      - **任务 2.2：实现“网络搜索专家”（Web Search Worker）**
        - **作用**: 负责执行外部网络搜索，弥补内部知识库的信息不足。
        - **操作**: 创建 `Uncocoon/uncocoon/agents/workers/web_search_worker.py`，封装对外部搜索引擎API的调用。
        - **文件**：`Uncocoon/uncocoon/agents/workers/web_search_worker.py`
        - **决策**：使用 **Tavily API**。我们已经通过`curl`命令在服务器上验证了其API `api.tavily.com` 的网络连通性，确认可以稳定访问。
      - **任务 2.3：实现“LLM生成专家”（LLM Generator Worker）**
        - **作用**: 负责根据收集到的信息和分析指令，生成深度分析报告。
        - **操作**: 创建 `Uncocoon/uncocoon/agents/workers/llm_generator_worker.py`，调用 `CoreLLMClient.chat_completion()` 并使用专门的Prompt。
        - **文件**：`Uncocoon/uncocoon/agents/workers/llm_generator_worker.py`

    - **第三阶段：改造Supervisor与集成**
      - **作用**: 将Agent团队整合为可执行的流程，并暴露给外部调用。
      - **任务 3.1：改造`Supervisor`的规划逻辑**
        - **作用**: 赋予 `Supervisor` 智能规划和动态调整计划的能力，使其能有效调度不同类型的Worker。
        - **操作**: 修改 `Uncocoon/uncocoon/agents/supervisor.py` 中的 `_make_planning` 和 `_update_planning` 方法，并适配Prompt模板。
        - **文件**：`Uncocoon/uncocoon/agents/supervisor.py`, `Uncocoon/uncocoon/prompts/planning_prompts.py`
      - **任务 3.2：实现“总指挥”`DeepSearch` Orchestrator**
        - **作用**: 作为整个多智能体流程的入口和协调者，负责实例化和驱动Agent团队。
        - **操作**: 创建 `Uncocoon/uncocoon/agents/orchestrator.py`，集成 `Deep Search MCP` 的核心调度逻辑。
        - **文件**：`Uncocoon/uncocoon/agents/orchestrator.py`
      - **任务 3.3：集成到`Uncocoon`后台服务API**
        - **作用**: 提供一个API接口，允许前端或其他服务触发深度分析报告的生成。
        - **操作**: 修改 `Uncocoon/uncocoon/api/core.py` 的 `generate_report_for_topic` 方法，使其调用新的 `DeepSearch` Orchestrator。
        - **文件**：`Uncocoon/uncocoon/api/core.py`, `Uncocoon/uncocoon/reporting.py` (其 `generate_topic_report` 方法将被替换或移除)

    - **第四阶段：优化与测试**
      - **作用**: 确保Agent的性能、质量和稳定性。
      - **任务 4.1：Prompt优化**
        - **作用**: 提升Agent的智能表现和报告质量。
      - **任务 4.2：错误处理与日志**
        - **作用**: 增强系统的健壮性和可维护性。
      - **任务 4.3：单元测试与集成测试**
        - **作用**: 验证各组件功能正确性及端到端流程的完整性。
- [ ] **任务4.2: 现有混合检索加固**
  - **结论**: 现有 LanceDB + BM25 + CrossEncoder 方案已覆盖大部分需求，引入 LangChain/LlamaIndex 只会复制已有功能且增加依赖，因此优先完善当前实现的索引刷新、召回指标和调试日志。
  - **下一步**:
    - [ ] 自动化 LanceDB/BM25 重建与健康检查；
    - [ ] 报告混合召回与重排指标，并写入 Agent 黑板供追踪；
    - [ ] 若仍出现维护瓶颈，再重新评估是否需要统一抽象。
- [ ] **任务4.3: Prompt & 模型治理中心（沿用现有栈）**
  - **结论**: 现阶段 Jinja2 模板 + Pydantic 配置即可满足 Prompt/模型治理，引入 Hydra 等更重框架无法明显降低复杂度，故聚焦在现有栈上补齐 registry、版本记录与多模型路由。
  - **下一步**:
    - [ ] 建立 `prompts/registry.yaml`、加载器与单测；
    - [ ] 在 `CoreLLMClient` 中实现多模型路由、重试、速率控制与 metrics；
    - [ ] 记录配置组合复杂度，待确有痛点再考虑更换配置框架。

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
