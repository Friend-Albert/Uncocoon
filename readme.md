# Uncocoon - 智能趋势发现与分析引擎

[![Status: Active](https://img.shields.io/badge/status-active-success.svg)]()
[![Python Version](https://img.shields.io/badge/python-3.10+-blue.svg)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)

**Uncocoon** 是一个自动化的信息处理与分析引擎。它旨在从您定制的信息源 (RSS) 中获取最新资讯，利用大语言模型 (LLM) 对信息进行智能分析、实体提取、趋势计算和摘要生成，最终通过一个动态仪表盘将洞察呈现给您，帮助您突破信息茧房，发现潜在的未来趋势。

![Uncocoon Dashboard](https://raw.githubusercontent.com/your-username/your-repo/main/docs/screenshot.png) 
*(请注意：您需要将上面的截图链接替换为您自己的项目截图)*

## ✨ 核心功能

*   **自动化信息流水线**: 高效且不间断地从您配置的 RSS 订阅源获取最新资讯，并进行去重。
*   **大模型驱动的深度处理**:
    *   **智能评估**: 依靠大模型判断新闻的重要性（高、中、低），并生成精炼摘要。
    *   **实体提取**: 从文章中提取关键实体（如公司、技术、人物等）。
*   **语义化趋势分析**:
    *   **实体-行业关联**: 利用向量嵌入技术，将文章实体与预定义行业进行语义匹配。
    *   **趋势分数计算**: 为匹配成功的行业累加热度分数，并实现时间衰减机制，确保趋势的时效性。
*   **动态Web仪表盘**:
    *   **热门趋势可视化**: 以图表形式直观展示当前最热门的行业趋势。
    *   **洞察简报**: 自动聚合每日重要信息，生成结构化的“最新洞察”和“历史简报”。
    *   **主题切换**: 支持浅色/深色主题，并能自动匹配操作系统偏好。
*   **RAG驱动的深度分析 (后台能力)**:
    *   **向量化存储**: 自动将所有处理过的文章进行向量化，并存入 `LanceDB` 向量数据库（LangChain 适配，按配置的 `embedding_dim` 截断/补零）。
    *   **按需报告生成**: 提供API端点，可以针对特定主题，利用RAG（检索增强生成）技术生成深度分析报告。

## 🏛️ 系统架构

系统采用**双进程架构**，将用户交互的前端服务与资源密集型的后台Agent彻底分离，以提升系统的健壮性和资源利用率。

该架构包含两个独立运行的进程：

1.  **前端Web服务 (`run_frontend.py`)**
    *   **职责**: 提供静态文件（HTML/CSS/JS）和数据查询API，响应用户在浏览器中的操作。
    *   **核心**: 使用一个轻量级的`APICore`，仅包含服务API所必需的只读数据库连接，内存占用极低。
    *   **流向**: `用户 -> 浏览器 -> 前端Web服务 -> 只读数据库`

2.  **后台Agent服务 (`run_backend.py`)**
    *   **职责**: 在后台执行所有重型和耗时的任务，如定时抓取RSS、调用LLM进行分析、计算趋势分数等。
    *   **核心**: 使用功能全面的`SmartBriefCore`，包含了数据处理所需的全套组件。
    *   **流向**: `定时任务 -> 后台Agent -> 数据抓取 -> LLM处理 -> 趋势分析 -> 读写数据库`

这种分离确保了即使用户访问量增大导致前端服务繁忙，也不会影响到后台关键数据处理任务的稳定运行。

## 🚀 安装与运行

> 重要变更：项目已切换到 LangChain 架构，向量存储使用 LanceDB（LangChain 适配），LLM/嵌入模型参数来自配置文件；嵌入维度不匹配时表会自动重建并清空旧向量，请先备份重要数据。

### 1. 克隆项目

```bash
git clone https://github.com/your-username/Uncocoon.git
cd Uncocoon
```

### 2. 安装依赖

项目依赖的 Python 包已在 `requirements.txt` 文件中列出（已切换 LangChain 架构）。建议在虚拟环境中使用 `pip` 进行安装：

```bash
python -m venv venv
source venv/bin/activate  # On Windows use `venv\Scripts\activate`
pip install -r requirements.txt
```

### 3. 配置应用

所有配置都在 `config/` 目录下进行。

1.  复制配置文件模板：
    ```bash
    cp config/config_example.yaml config/config.yaml
    ```
2.  编辑 `config/config.yaml` 文件，并填入您的个人信息：
    *   **`rss_feeds`**: 添加您想关注的 RSS 订阅源链接列表。
    *   **`text_model` / `embedding_model`**:
        *   `api_key` / `base_url` / `model_name`: 必填。系统已切换至 LangChain，调用基于 ChatOpenAI + 自定义 Embeddings。
        *   `embedding_dim`: **必须**配置，向量存储会按此维度截断/补零并重建 LanceDB 表（与模型输出维度不符时旧向量会被覆盖）。
    *   **`lancedb`**: 配置路径与集合名。若表向量维度不匹配，会自动重建（数据清空），生产环境请先备份。
    *   **`rss_feeds`**: 保持现有格式；对易触发反爬的域名，可在抓取器代码/配置中补充定制 headers/cookies（默认已对 36kr 加 UA/Referer，正文为空时可回退摘要）。
    *   **`smtp`**: (可选) 如果需要邮件推送功能，请完整填写您的 SMTP 服务器信息。

### 4. 运行服务

您需要**分别在两个终端**中启动前端和后台服务。

**终端 1: 启动后台Agent**
```bash
python run_backend.py
```
此服务将根据您在 `config.yaml` 中设定的时间表，在后台自动执行数据抓取和分析任务。

**终端 2: 启动前端Web服务**
```bash
python run_frontend.py
```
服务启动后，您可以通过浏览器访问 `http://127.0.0.1:8000` 来查看Uncocoon仪表盘。

## 🛠️ 项目结构

```
Uncocoon/
├── config/
│   ├── config_example.yaml   # 配置文件模板
│   └── config.yaml           # 您的本地配置 (git ignored)
├── data/                     # 存放 SQLite 数据库文件
├── lancedb_db/               # 存放 LanceDB 向量数据库
├── logs/                     # 日志文件
├── static/                   # 前端静态文件 (HTML, CSS, JS)
├── tutorial/                 # 项目开发过程中的技术博客沉淀
├── uncocoon/
│   ├── __init__.py
│   ├── agent.py              # 核心Agent与任务调度器
│   ├── api/
│   │   ├── core.py           # 轻量级API核心
│   │   └── server.py         # FastAPI 服务定义 (不含启动逻辑)
│   ├── core.py               # 重型后台核心
│   ├── llm/                  # LangChain 客户端、Agents、Embeddings（默认绕过 tiktoken）
│   ├── storage/              # 向量存储（LangChain LanceDB 版）等
│   ├── ... (其他核心模块)
│   └── prompts/              # 存放所有 LLM Prompts
├── run_backend.py            # 后台Agent服务入口
├── run_frontend.py           # 前端Web服务入口
├── requirements.txt          # Python 依赖
└── readme.md                 # 本文档
```
