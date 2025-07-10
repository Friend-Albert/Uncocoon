## **SmartBrief 智能信息聚合体 - 模块设计文档**

### 1. 系统概述

本文档旨在为 SmartBrief 项目提供技术层面的模块化设计方案。系统核心是围绕一个自动化的工作流：**获取信息 -> 智能处理 -> 持久化存储 -> 精准推送**。我们将采用面向服务的模块化架构，确保各部分职责单一、易于维护和扩展。

### 2. 系统架构

系统将由以下几个核心模块构成，它们通过明确定义的接口和共享的数据库进行协作：

```
+-----------------+      +------------------+      +-----------------+
|                 |      |                  |      |                 |
|  Scheduler      |----->|  Data Fetcher    |----->|  LLM Processor  |
|  (main.py)      |      | (data_fetcher.py)|      | (llm_processor.py)|
|                 |      |                  |      |                 |
+-------+---------+      +--------+---------+      +--------+--------+
        |                         |                         |
        |                         |                         |
        |         +---------------v---------------+         |
        |         |                               |         |
        +--------->         Database (SQLite)     <---------+
                  |       (database.py)           |
        +--------->                               <---------+
        |         +-------------------------------+         |
        |                                                   |
        |                                                   |
+-------v---------+                                         |
|                 |                                         |
|  Notifier       |<----------------------------------------+
| (notifier.py)   |
|                 |
+-----------------+
```

### 3. 模块详细设计

#### 3.1. `data_fetcher.py` - 资讯获取与预处理模块

*   **核心职责:**
    1.  从配置文件中读取所有 RSS 订阅源。
    2.  并发地抓取所有源的最新文章。
    3.  使用文章链接（URL）作为唯一标识，进行去重，只处理新文章。
    4.  （可选）根据配置文件中的关键词列表，对文章标题和内容进行初步筛选。
*   **对外接口/函数:**
    *   `get_new_articles() -> List[Dict]`: 返回一个包含新文章的列表。列表中的每个元素是一个字典，结构为：`{'title': str, 'link': str, 'content': str, 'published_date': datetime}`。
*   **依赖库:**
    *   `feedparser`: 用于解析 RSS 和 Atom 源。
    *   `requests` / `httpx`: 用于网络请求，支持并发。

#### 3.2. `llm_processor.py` - 大模型智能处理模块

*   **核心职责:**
    1.  与 OpenAI API 进行交互，**支持 Function Calling/Tool Use**。
    2.  **执行两阶段新闻处理**:
        *   **第一阶段 (快速评估)**: 基于新闻标题和 RSS 摘要，快速评估其重要性（高、中、低、不重要）。
        *   **第二阶段 (深度分析)**: 如果新闻被评为“高”或“中”重要性，**触发 Function Call 调用一个内部网页抓取工具**，读取新闻源链接的全文内容。随后，基于全文生成一个更详尽、更准确的摘要（不超过100字）。对于“低”重要性的新闻，则只生成一句话简介(10-30字)。
    3.  解析大模型返回的结构化数据（重要性、摘要、关键实体）。
    4.  处理简报分析：从数据库获取指定周期内的新闻，构建 Prompt，生成“时事简评”和“未来关注点”。
*   **对外接口/函数:**
    *   `process_single_article(article: Dict) -> Optional[Dict]`: 接收单条文章数据，执行两阶段处理，并返回一个包含大模型分析结果的字典。如果第一阶段判断为“不重要”，则返回 `None`。返回结构：`{'importance': str, 'summary': str, 'entities': List[str]}`。其中 `summary` 对于高、中重要性新闻是**深度摘要**，对于低重要性新闻是**一句话简介**。
    *   `generate_briefing_analysis(articles: List[Dict]) -> Dict`: 接收一个周期内所有高、中重要性的新闻列表，返回包含“时事简评”和“未来关注点”的字典。返回结构：`{'review': str, 'focus_points': List[Dict]}`。
*   **依赖库:**
    *   `openai`: OpenAI 官方 Python 库。
    *   `requests`: 用于实现 Function Call 内部的网页抓取工具。
    *   `beautifulsoup4`: 用于解析网页 HTML 内容。

#### 3.3. `database.py` - 数据存储模块

*   **核心职责:**
    1.  初始化 SQLite 数据库和表结构。
    2.  提供所有数据库的 CRUD (增删改查) 操作接口，将 SQL 语句与业务逻辑解耦。
    3.  存储重要性为“高”、“中”、“低”的新闻及其相关分析数据。
*   **数据库表结构设计:**

    **`articles` 表**

| 列名 | 数据类型 | 描述 |
| :--- | :--- | :--- |
| `id` | INTEGER | 主键，自增 |
| `title` | TEXT | 文章标题 |
| `link` | TEXT | 文章原始链接 (UNIQUE, 用于去重) |
| `published_time` | DATETIME | 文章发布时间 |
| `importance` | TEXT | 重要性等级 (高, 中, 低) |
| `summary` | TEXT | 大模型生成的一句话简介 |
| `entities` | TEXT | 关键实体列表 (存储为 JSON 字符串) |
| `is_sent_in_briefing` | BOOLEAN | 是否已在定时简报中推送 (默认 FALSE) |
| `is_sent_as_alert` | BOOLEAN | 是否已作为重大事件推送 (默认 FALSE) |

*   **对外接口/函数:**
    *   `initialize_db()`: 创建数据库和表。
    *   `article_exists(link: str) -> bool`: 检查具有给定链接的文章是否已存在。
    *   `save_article(article_data: Dict)`: 将处理后的文章数据存入数据库。
    *   `get_unsent_articles_for_briefing() -> List[Dict]`: 获取所有未在简报中发送过的高、中、低重要性文章。
    *   `get_article_by_id(id: int) -> Dict`: 根据 ID 获取文章。
    *   `mark_article_as_sent(article_id: int, type: str)`: 标记文章为已发送（`type` 为 'briefing' 或 'alert'）。

#### 3.4. `notifier.py` - 推送服务模块

*   **核心职责:**
    1.  格式化邮件内容。
    2.  连接到 SMTP 服务器并发送邮件。
*   **对外接口/函数:**
    *   `send_instant_alert(article: Dict)`: 格式化并立即发送重大事件提醒邮件。
    *   `send_scheduled_briefing(analysis: Dict, articles: List[Dict])`: 格式化并发送每日定时简报。
*   **依赖库:**
    *   `smtplib`: Python 内置的邮件发送库。
    *   `email`: Python 内置的邮件内容处理库。

#### 3.5. `main.py` / `scheduler.py` - 主控与调度模块

*   **核心职责:**
    1.  程序的入口点。
    2.  加载配置文件。
    3.  初始化所有其他模块（数据库、LLM 处理器等）。
    4.  设置并运行定时任务：
        *   **任务1 (高频):** 每 10 分钟执行一次新闻获取和处理流程。
        *   **任务2 (低频):** 每天在指定时间（如 08:00 和 18:00）执行简报生成和推送流程。
*   **工作流逻辑:**
    *   **新闻处理流 (每10分钟):**
        1.  调用 `data_fetcher.get_new_articles()`。
        2.  遍历新文章，对每篇文章：
        3.  调用 `llm_processor.process_single_article()`。
        4.  如果返回结果不为 `None`：
            a. 将文章原文和处理结果合并，调用 `database.save_article()`。
            b. 如果重要性为“高”，立即调用 `notifier.send_instant_alert()` 并更新数据库状态。
    *   **简报推送流 (定时):**
        1.  调用 `database.get_unsent_articles_for_briefing()` 获取待推送新闻。
        2.  调用 `llm_processor.generate_briefing_analysis()` 生成宏观分析。
        3.  调用 `notifier.send_scheduled_briefing()` 发送邮件。
        4.  更新所有已发送新闻在数据库中的状态。
*   **依赖库:**
    *   `apscheduler` 或类似的调度库 (或者直接使用系统的 `cron`)。
    *   `pyyaml` 或 `configparser` 用于读取配置。

### 4. 配置文件 (`config.yaml`)

系统将使用一个外部 YAML 文件进行配置，方便用户自定义，无需修改代码。

```yaml
# ---------------- SmartBrief Config ----------------

# RSS 订阅源列表
rss_feeds:
  - "https://www.theverge.com/rss/index.xml"
  - "https://techcrunch.com/feed/"
  - "http://www.wsj.com/xml/rss/3_7455.xml" # WSJ Markets

# (可选) 初步筛选的关键词，如果为空则不进行此步骤
filter_keywords:
  - "AI"
  - "semiconductor"
  - "inflation"
  - "interest rate"
  - "NVIDIA"
  - "Tesla"

# OpenAI API 配置
openai:
  api_key: "sk-..."
  model: "gpt-4-turbo" # 建议使用支持JSON模式的模型

# 数据库配置
database:
  path: "./smartbrief.db"

# 定时任务配置
scheduler:
  fetch_interval_minutes: 10
  briefing_times: # 24小时制
    - "08:00"
    - "18:00"

# 邮件推送配置 (SMTP)
smtp:
  server: "smtp.example.com"
  port: 587
  username: "your_email@example.com"
  password: "your_password"
  sender_email: "your_email@example.com"
  receiver_email: "recipient@example.com"

```