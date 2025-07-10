# SmartBrief - 智能信息聚合体

SmartBrief 是一个自动化的信息处理系统，旨在从您定制的信息源 (RSS) 中获取最新资讯，利用大语言模型 (LLM) 对信息进行智能分析、评估和摘要，并最终通过电子邮件将高度浓缩的简报或重要事件提醒精准推送给您。

## 核心功能

*   **持续获取关键信息**：高效且不间断地从您配置的 RSS 订阅源获取最新科技和财经资讯。
*   **大模型智能筛选与深度摘要**：依靠大模型判断新闻的重要性（高、中、低），直接过滤掉“不重要”的新闻，并生成精炼的摘要。
*   **智能时事简评与未来洞察**：大模型将对简报周期内的重要事件进行宏观总结，并指出未来值得关注的对象。
*   **双轨精准推送**：提供包含深度分析的**定时简报**，以及针对“高”重要性事件的**即时提醒**。

## 系统架构

系统由多个核心模块构成，它们通过明确定义的接口和共享的数据库进行协作，实现一个自动化的工作流：**获取信息 -> 智能处理 -> 持久化存储 -> 精准推送**。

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

## 安装与部署

### 1. 克隆项目

```bash
git clone <your-repository-url>
cd SmartBrief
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
*   **`openai`**:
    *   `api_key`: **必须**填写真实的 API 密钥。
    *   `base_url`: 如果您使用代理或非官方接口，请填写对应的 URL。
    *   `model`: 选择您希望使用的模型。
*   **`database`**: 数据库文件的存储路径，默认为 `./data/important.db`。
*   **`deduplication_db`**: 去重数据库的存储路径，默认为 `./data/dedup.db`。
*   **`scheduler`**:
    *   `fetch_interval_minutes`: 设定抓取新闻的频率（分钟）。
    *   `briefing_times`: 设定每天发送定时简报的时间点（24小时制）。
*   **`smtp`**:
    *   **必须**完整填写您的 SMTP 服务器信息（服务器地址、端口、用户名、密码），以便邮件推送功能正常工作。
    *   `receiver_email`: 填写接收简报的邮箱地址。

## 如何运行

完成安装和配置后，直接运行主程序即可启动服务：

```bash
python -m smartbrief.main
```

Agent 将在后台自动开始执行任务。您可以查看 `logs/smartbrief.log` 文件来监控其运行状态和输出。

## 项目结构

```
SmartBrief/
├── config/
│   └── config.yaml           # 核心配置文件
├── data/                     # 存放数据库文件
├── docs/                     # 项目文档
├── logs/                     # 日志文件
├── smartbrief/
│   ├── __init__.py
│   ├── main.py               # 主程序入口与任务调度
│   ├── data_fetcher.py       # 数据获取模块
│   ├── llm_processor.py      # LLM处理模块
│   ├── database.py           # 主数据库模块
│   ├── deduplication_db.py   # 去重数据库模块
│   ├── notifier.py           # 邮件通知模块
│   └── logger_config.py      # 日志配置
├── tests/                    # 测试用例
└── requirements.txt          # Python 依赖
└── readme.md                 # 本文档
```
