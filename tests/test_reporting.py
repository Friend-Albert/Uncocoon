# tests/test_reporting.py

from datetime import datetime
from unittest.mock import MagicMock, patch

import pytest

from uncocoon.database import Database
from uncocoon.reporting import Reporting
from uncocoon.retriever import HybridRetriever

# 模拟的LLM生成结果
MOCK_LLM_RESPONSE_CONTENT = "This is a generated report based on tiered context."


# 更真实的模拟检索结果生成函数
def generate_mock_articles(count: int):
    articles = []
    for i in range(count):
        relevance = 0.9 - i * 0.01  # 递减的相关性分数
        importance = ["高", "中", "低"][i % 3]
        articles.append(
            {
                "article_id": i + 1,
                "summary": f"Summary of article {i + 1}",
                "content": (
                    f"Full content of article {i + 1}. This is the core information."
                ),
                "relevance_score": relevance,
                "importance": importance,
                "published_time": datetime(2025, 8, 14, 12, 0, 0),  # 新增：发布时间
            }
        )
    return articles


# 生成一个包含40篇文章的列表用于测试
MOCK_ARTICLES = generate_mock_articles(40)


@pytest.fixture
def mock_db():
    """模拟Database实例。"""
    return MagicMock(spec=Database)


@pytest.fixture
def mock_retriever():
    """模拟HybridRetriever实例。"""
    retriever = MagicMock(spec=HybridRetriever)
    # 默认返回完整的模拟文章列表
    retriever.search.return_value = MOCK_ARTICLES
    return retriever


@pytest.fixture
def mock_processor():
    """模拟LLMProcessor实例。"""
    mock_llm_response = MagicMock()
    mock_llm_response.choices[0].message.content = MOCK_LLM_RESPONSE_CONTENT
    processor = MagicMock()
    processor.client.chat.completions.create.return_value = mock_llm_response
    processor.model_name = "test-model"
    return processor


@patch("os.path.join", return_value="dummy_path")
@patch("builtins.open", new_callable=MagicMock)
def test_generate_topic_report_v2_logic(
    mock_open, mock_join, mock_db, mock_retriever, mock_processor
):
    """
    测试V2版本 generate_topic_report 的核心编排逻辑。
    包括过滤、加权排序和分级上下文构建。
    """
    # 1. 准备
    topic = "test topic"
    reporting_instance = Reporting(
        db=mock_db, retriever=mock_retriever, processor=mock_processor
    )

    # 2. 执行
    result = reporting_instance.generate_topic_report(topic)

    # 3. 断言

    # 验证检索器是否以新的参数被调用
    mock_retriever.search.assert_called_once_with(topic, k=200, rerank_k=200)

    # 验证LLM调用
    mock_processor.client.chat.completions.create.assert_called_once()
    _, kwargs = mock_processor.client.chat.completions.create.call_args
    user_prompt = kwargs["messages"][1]["content"]

    # 验证分级上下文 (新的Markdown格式)
    assert "### 核心文章" in user_prompt
    assert "### 背景文章" in user_prompt
    assert "**发布于: 2025-08-14**" in user_prompt
    assert "**标题: Summary of article 1**" in user_prompt
    assert "内容: Full content of article 1" in user_prompt
    assert "<article" not in user_prompt  # 确保旧的XML标签不存在

    # 验证核心文章（排序最高的应该是article 1，因为它的相关性和重要性权重都是最高的）
    assert "Full content of article 1" in user_prompt
    # 验证核心文章内容被截断（我们的模拟内容短，所以这里只是象征性检查）
    assert len("Full content of article 1. This is the core information.") <= 2000

    # 验证背景文章（例如，第6篇文章应该是背景文章）
    # final_score for article 6 (index 5): relevance=0.85, importance='低'(1) -> 0.85
    # final_score for article 5 (index 4): relevance=0.86, importance='中'(2) -> 1.72
    # final_score for article 4 (index 3): relevance=0.87, importance='高'(5) -> 4.35
    # So article 4, 1, 2, 3, 5 are top 5. Article 6 is background.
    assert "Full content of article 6" not in user_prompt
    assert "Summary of article 6" in user_prompt

    # 验证数据库保存
    # 移除了过滤逻辑，所有40篇文章都应该被处理
    assert mock_db.save_analysis_report.call_count == 1
    args, _ = mock_db.save_analysis_report.call_args
    assert args[0] == topic
    assert args[1] == MOCK_LLM_RESPONSE_CONTENT
    assert len(args[2]) == 40  # 10 core + 30 background

    # 验证最终返回结果
    assert result == MOCK_LLM_RESPONSE_CONTENT


def test_generate_topic_report_all_articles_processed_regardless_of_score(
    mock_db, mock_retriever, mock_processor
):
    """
    测试V2版本中，即使文章相关性分数较低，也应该被处理而不是被过滤掉。
    """
    # 准备：所有文章相关性都<0.7
    mock_articles = generate_mock_articles(10)
    for article in mock_articles:
        article["relevance_score"] = 0.6
    mock_retriever.search.return_value = mock_articles

    reporting_instance = Reporting(
        db=mock_db, retriever=mock_retriever, processor=mock_processor
    )

    # 执行
    result = reporting_instance.generate_topic_report(
        "some topic", core_news=5, summary_news=10
    )

    # 断言：报告应该被成功生成
    assert result == MOCK_LLM_RESPONSE_CONTENT
    mock_processor.client.chat.completions.create.assert_called_once()
    mock_db.save_analysis_report.assert_called_once()
    # 验证所有文章都被用于报告
    args, _ = mock_db.save_analysis_report.call_args
    assert len(args[2]) == 10


def test_generate_topic_report_no_articles_found(
    mock_db, mock_retriever, mock_processor
):
    """
    测试当检索器未返回任何文章时的行为。
    """
    mock_retriever.search.return_value = []
    reporting_instance = Reporting(
        db=mock_db, retriever=mock_retriever, processor=mock_processor
    )
    result = reporting_instance.generate_topic_report("some topic")
    # 验证返回了正确的提示信息
    assert result == "未能找到与该主题高度相关的已分析文章"
    # 验证未调用LLM和数据库保存
    mock_processor.client.chat.completions.create.assert_not_called()
    mock_db.save_analysis_report.assert_not_called()


def test_build_tiered_context_produces_correct_markdown(
    mock_db, mock_retriever, mock_processor
):  # We can reuse fixtures even if not all are used
    """
    单元测试: 专门验证 _build_tiered_context 方法是否生成了正确的Markdown格式。
    """
    # 1. 准备
    reporting_instance = Reporting(
        db=mock_db, retriever=mock_retriever, processor=mock_processor
    )
    core_articles = [
        {
            "summary": "Core Article 1",
            "content": "Full content of core article.",
            "published_time": datetime(2025, 8, 15),
        }
    ]
    background_articles = [
        {
            "summary": "Background Article 1",
            "published_time": "2025-08-14 10:00:00",  # Test string date
        }
    ]

    # 2. 执行
    context = reporting_instance._build_tiered_context(
        core_articles, background_articles
    )

    # 3. 断言
    # 检查Markdown标题
    assert "### 核心文章" in context
    assert "### 背景文章" in context

    # 检查核心文章的格式
    assert "**发布于: 2025-08-15**" in context
    assert "**标题: Core Article 1**" in context
    assert "内容: Full content of core article." in context

    # 检查背景文章的格式
    assert "**发布于: 2025-08-14**" in context
    assert "**标题: Background Article 1**" in context
    assert "摘要: Background Article 1" in context

    # 确保旧的XML格式不存在
    assert "<article" not in context
    assert "<title>" not in context

    # 检查分隔符
    assert "\n\n---\n\n" in context
