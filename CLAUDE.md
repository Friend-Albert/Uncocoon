# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## 项目概述

**Uncocoon** 是一个智能趋势发现与分析引擎，自动处理RSS源，使用大语言模型进行智能分析、实体提取、趋势计算，并通过动态仪表盘呈现洞察，帮助用户突破信息茧房，发现潜在的未来趋势。

## 开发命令

### 运行应用
系统采用双进程架构，需要两个独立的终端：

**终端1：启动后台Agent**
```bash
python run_backend.py
```
运行SmartBriefScheduler进行数据处理任务。

**终端2：启动前端Web服务**
```bash
python run_frontend.py
```
启动FastAPI服务器，可通过 http://127.0.0.1:8000 访问

### 测试
```bash
# 运行所有测试
pytest

# 运行特定测试文件
pytest tests/test_data_fetcher.py

# 运行测试并生成覆盖率报告
pytest --cov=uncocoon
```

### 代码质量
```bash
# 代码检查
ruff check .

# 代码格式化
ruff format .
```

## 系统架构

### 双进程架构
系统将前端和后台分离为独立进程：

1. **前端Web服务** (`run_frontend.py`): 轻量级API服务，使用 `APICore` 进行只读数据库操作
2. **后台Agent服务** (`run_backend.py`): 重型处理，使用 `SmartBriefCore` 包含完整组件

### 核心组件

#### SmartBriefCore (`uncocoon/core.py`)
主要业务逻辑处理器，包含：
- **数据处理流水线**: 获取、处理、存储和向量化文章
- **LLM集成**: 使用 `LLMProcessor` 进行文章分析和简报生成
- **趋势分析**: 集成 `TrendAnalyzer` 进行实体-行业匹配和评分
- **向量存储**: 使用 `VectorStore` (LanceDB) 进行语义搜索和RAG
- **通知系统**: 通过飞书发送高重要性通知

#### 多智能体系统 (`uncocoon/agents/`)
- **Supervisor** (`supervisor.py`): 编排研究工作流，创建和管理任务规划
- **Workers**: 不同任务的专业智能体：
  - 知识库专家
  - 差距分析专家
  - 网络搜索专家
  - LLM生成专家

#### API层 (`uncocoon/api/`)
- **Server** (`server.py`): 带速率限制的FastAPI应用
- **Core** (`core.py`): 轻量级API专用版本的SmartBriefCore

#### 存储层
- **Database** (`storage/database.py`): SQLite结构化数据存储
- **Vector Store** (`storage/vector_store.py`): LanceDB向量存储用于嵌入和RAG
- **Deduplication** (`storage/deduplication_db.py`): 链接和内容去重

#### 服务层
- **Data Fetcher** (`services/data_fetcher.py`): RSS源处理，带去重功能
- **Trend Analyzer** (`services/trend_analyzer.py`): 实体-行业语义匹配
- **Notifier** (`services/notifier.py`): 飞书机器人通知
- **Retriever** (`services/retriever.py`): 基于RAG的内容检索

### LLM工作流 (`uncocoon/llm/workflows/`)
专门的提示词模板和处理逻辑：
- 文章分析和重要性评分
- 简报生成和宏观分析
- 趋势分析和聚类
- 深度搜索和报告生成

## 配置

所有配置在 `config/config.yaml` 中（从 `config_example.yaml` 复制）：

关键配置部分：
- `rss_feeds`: RSS订阅URL列表
- `text_model`: LLM配置（API密钥、基础URL、模型名称）
- `embedding_model`: 嵌入模型配置，需指定维度
- `smtp`: 可选邮件通知设置
- `trends`: 趋势分析参数（衰减因子、最大趋势数）
- `costs`: LLM成本计算，用于使用量跟踪

## 开发注意事项

### 添加新的RSS源
在config.yaml中的 `rss_feeds` 添加URL。系统自动处理去重。

### 趋势分析工作流
1. 使用LLM从文章中提取实体
2. 使用语义相似度将实体匹配到预定义行业
3. 对趋势分数应用时间衰减
4. 定期聚类孤儿实体以发现新趋势

### 多智能体研究流程
Supervisor智能体编排4阶段流程：
1. 知识库搜索
2. 差距分析
3. 网络搜索缺失信息
4. 综合报告生成（自动分解）

### 向量存储
文章摘要和简报都会向量化用于：
- 语义搜索和检索
- 基于RAG的报告生成
- 趋势聚类和分析

## 测试策略

测试按组件组织：
- `test_data_fetcher.py`: RSS处理和去重
- `test_deduplication_service.py`: 链接和内容去重逻辑
- `test_placeholder.py`: 未来测试扩展的占位符

提交更改前运行测试以确保系统稳定性。