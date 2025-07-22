# Uncocoon - 智能信息茧房突破工具

Uncocoon (原 SmartBrief) 是一个自动化的信息处理与分析系统。它旨在从您定制的信息源 (RSS) 中获取最新资讯，利用大语言模型 (LLM) 对信息进行智能分析、评估和摘要，并通过多种方式将提炼后的信息呈现给您。最终目标是帮助您突破信息茧房，发现信息的深层连接，并生成针对特定主题的深度分析报告。

## 核心功能

*   **持续获取关键信息**：高效且不间断地从您配置的 RSS 订阅源获取最新科技和财经资讯。
*   **大模型智能筛选与深度摘要**：依靠大模型判断新闻的重要性（高、中、低），直接过滤掉“不重要”的新闻，并生成精炼的摘要。
*   **双轨精准推送**：
    *   **定时简报**：提供包含宏观分析和未来关注点的每日/每周简报。
    *   **即时提醒**：(规划中) 针对“高”重要性事件的即时提醒。
*   **RAG 驱动的深度分析 (核心)**：
    *   **向量化存储**：自动将所有处理过的文章和简报内容进行向量化，并存入 `LanceDB` 向量数据库。
    *   **主题报告生成**：您可以指定一个主题（例如 "英伟达的AI芯片战略"），系统将利用RAG（检索增强生成）技术，从数据库中检索所有相关信息，并生成一份全面、深刻的分析报告。
*   **动态配置与成本监控**：
    *   **热重载**：无需重启服务即可动态加载修改后的配置文件。
    *   **成本估算**：对 LLM API 的调用进行成本估算，并在简报中展示。

## 系统架构

系统采用模块化设计，通过一个核心代理 (`Agent`) 来调度和协调各个模块，实现一个自动化的工作流：**获取 -> 处理 -> 存储 -> 向量化 -> 通知/分析**。

```mermaid
graph TD
    subgraph "调度与执行"
        A[Scheduler (main.py)] --> B{SmartBrief Agent};
    end

    subgraph "数据处理流水线"
        B --> C[1. Data Fetcher];
        C --> D[2. LLM Processor];
        D --> E{3. 持久化};
    end

    subgraph "存储层"
        E --> F[SQLite (database.py)];
        E --> G[LanceDB (vector_store.py)];
        C --> H[Deduplication DB (deduplication_db.py)];
    end

    subgraph "输出与交互"
        B --> I[Notifier (Email)];
        J[User/API] --> K[Reporting Engine];
        K --> G;
        K --> D;
        K --> L[分析报告];
    end

    style F fill:#f9f,stroke:#333,stroke-width:2px
    style G fill:#ccf,stroke:#333,stroke-width:2px
    style H fill:#f9f,stroke:#333,stroke-width:2px
    style I fill:#9cf,stroke:#333,stroke-width:2px
    style L fill:#9cf,stroke:#333,stroke-width:2px
```

## 安装与部署

### 1. 克隆项目

```bash
git clone <your-repository-url>
cd Uncocoon
```

### 2. 安装依赖

项目依赖的 Python 包已在 `requirements.txt` 文件中列出。请运行以下命令进行安装：

```bash
pip install -r requirements.txt
```

### 3. 配置应用

所有配置都在 `config/config.yaml` 文件中进行。在首次运行前，请务必检查并修改以下配置：

*   **`rss_feeds`**: 添加您想关注的 RSS 订阅源链接列表。
*   **`filter_keywords`**: (可选) 设置关键词以进行初步筛选，留空则处理所有文章。
*   **`text_model` / `embedding_model`**:
    *   `api_key`: **必须**填写真实的 API 密钥。
    *   `base_url`: 如果您使用代理或非官方接口，请填写对应的 URL。
    *   `model_name`: 选择您希望使用的文本生成和 embedding 模型。
    *   `embedding_dim`: 配置 embedding 模型的输出维度。
*   **`database` / `deduplication_db` / `lancedb`**: 各数据库文件的存储路径。
*   **`scheduler`**:
    *   `fetch_interval_minutes`: 设定抓取新闻的频率（分钟）。
    *   `briefing_times`: 设定每天发送定时简报的时间点（24小时制）。
*   **`smtp`**:
    *   **必须**完整填写您的 SMTP 服务器信息（服务器地址、端口、用户名、密码），以便邮件推送功能正常工作。
    *   `receiver_email`: 填写接收简报的邮箱地址。

## 如何运行

完成安装和配置后，直接运行主程序即可启动服务：

```bash
python main.py
```

Agent 将在后台自动开始执行任务。您可以查看 `logs/smartbrief.log` 文件来监控其运行状态和输出。

## 项目结构

```
Uncocoon/
├── config/
│   └── config.yaml           # 核心配置文件
├── data/                     # 存放 SQLite 数据库文件
├── lancedb_db/               # 存放 LanceDB 向量数据库
├── logs/                     # 日志文件
├── smartbrief/
│   ├── __init__.py
│   ├── agent.py              # 核心代理与任务调度器
│   ├── config.py             # 配置管理模块
│   ├── data_fetcher.py       # 数据获取模块
│   ├── database.py           # 主数据库模块 (SQLite)
│   ├── deduplication_db.py   # 去重数据库模块
│   ├── llm_processor.py      # LLM处理模块
│   ├── logger_config.py      # 日志配置
│   ├── notifier.py           # 邮件通知模块
│   ├── reporting.py          # RAG报告生成模块
│   ├── vector_store.py       # 向量数据库模块 (LanceDB)
│   └── prompts/              # 存放所有 LLM Prompts
├── main.py                   # 主程序入口
├── requirements.txt          # Python 依赖
└── readme.md                 # 本文档
```