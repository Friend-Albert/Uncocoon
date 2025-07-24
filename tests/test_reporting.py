# tests/test_reporting.py

from unittest.mock import MagicMock, patch

import pytest

from uncocoon.database import Database
from uncocoon.reporting import Reporting
from uncocoon.retriever import HybridRetriever

# 模拟的检索结果
MOCK_RETRIEVED_ARTICLES = [
    {
        "article_id": 1,
        "summary": "Summary of article 1",
        "content": "Content of article 1",
    },
    {
        "article_id": 2,
        "summary": "Summary of article 2",
        "content": "Content of article 2",
    },
]

# 模拟的LLM生成结果
MOCK_LLM_RESPONSE_CONTENT = "This is a generated report about the topic."


@pytest.fixture
def mock_db():
    """模拟Database实例。"""
    return MagicMock(spec=Database)


@pytest.fixture
def mock_retriever():
    """模拟HybridRetriever实例。"""
    retriever = MagicMock(spec=HybridRetriever)
    retriever.search.return_value = MOCK_RETRIEVED_ARTICLES
    return retriever


@pytest.fixture
def mock_processor():
    """模拟LLMProcessor实例及其嵌套的client。"""
    mock_llm_response = MagicMock()
    mock_llm_response.choices[0].message.content = MOCK_LLM_RESPONSE_CONTENT

    processor = MagicMock()
    processor.client = MagicMock()
    processor.client.chat = MagicMock()
    processor.client.chat.completions = MagicMock()
    processor.client.chat.completions.create.return_value = mock_llm_response
    processor.model_name = "test-model"
    return processor


@patch("os.path.join", return_value="dummy_path")
@patch("builtins.open", new_callable=MagicMock)
def test_generate_topic_report(
    mock_open, mock_join, mock_db, mock_retriever, mock_processor
):
    """
    测试 generate_topic_report 方法的核心编排逻辑。
    """
    # 1. 准备 (Arrange)
    topic = "test topic"
    reporting_instance = Reporting(
        db=mock_db, retriever=mock_retriever, processor=mock_processor
    )

    # 2. 执行 (Act)
    result = reporting_instance.generate_topic_report(topic)

    # 3. 断言 (Assert)

    # 验证检索器是否被正确调用
    mock_retriever.search.assert_called_once_with(topic, k=20, rerank_k=5)

    # 验证LLM处理器是否被正确调用
    mock_processor.client.chat.completions.create.assert_called_once()
    # 提取传递给LLM的参数
    _, kwargs = mock_processor.client.chat.completions.create.call_args
    # 验证上下文是否被正确构建
    user_prompt = kwargs["messages"][1]["content"]
    assert "Summary of article 1" in user_prompt
    assert "Content of article 2" in user_prompt

    # 验证数据库是否被正确调用以保存报告
    expected_source_ids = [1, 2]
    mock_db.save_analysis_report.assert_called_once_with(
        topic, MOCK_LLM_RESPONSE_CONTENT, expected_source_ids
    )

    # 验证最终返回结果是否正确
    assert result == MOCK_LLM_RESPONSE_CONTENT


def test_generate_topic_report_no_articles_found(
    mock_db, mock_retriever, mock_processor
):
    """
    测试当检索器未返回任何文章时的行为。
    """
    # 准备：让检索器返回一个空列表
    mock_retriever.search.return_value = []
    reporting_instance = Reporting(
        db=mock_db, retriever=mock_retriever, processor=mock_processor
    )

    # 执行
    result = reporting_instance.generate_topic_report("some topic")

    # 断言
    assert result == "未能找到与该主题相关的已分析文章。"
    # 确保LLM和数据库保存方法没有被调用
    mock_processor.client.chat.completions.create.assert_not_called()
    mock_db.save_analysis_report.assert_not_called()
