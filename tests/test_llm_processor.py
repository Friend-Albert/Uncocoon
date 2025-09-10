# tests/test_llm_processor.py

from unittest.mock import MagicMock, patch

import pytest

from uncocoon.exceptions import LLMConnectionError
from uncocoon.llm_processor import LLMProcessor

# 一个用于模拟的常量，代表文章的完整内容
MOCKED_FULL_CONTENT = "This is the mocked full text of the article."


@pytest.fixture
def mock_llm_processor():
    """
    一个Pytest Fixture，用于创建一个LLMProcessor实例，并将其所有内部依赖（Agents）模拟掉。
    这使得我们可以专注于测试LLMProcessor自身的协调逻辑，而无需关心Agent的内部实现。
    """
    # 我们通过patch来拦截Agent类的构造函数。
    # 当LLMProcessor尝试创建这些Agent时，它实际上会得到我们预设的模拟对象(mock)。
    with (
        patch("uncocoon.llm_processor.CoreLLMClient"),
        patch("uncocoon.llm_processor.ContentFetcher"),
        patch("uncocoon.llm_processor.ArticleAgent") as mock_article_agent_class,
        patch("uncocoon.llm_processor.BriefingAgent"),
        patch("uncocoon.llm_processor.TrendAgent"),
    ):
        # 创建一个模拟的Agent实例，当ArticleAgent类被调用时，就会返回这个实例
        mock_agent_instance = MagicMock()
        mock_article_agent_class.return_value = mock_agent_instance

        # 现在，可以安全地创建LLMProcessor了，它内部的 agetn 都将是我们的模拟对象
        processor = LLMProcessor()
        processor.reset_stat()

        # 使用yield将processor和模拟的agent实例提供给测试函数
        yield processor, mock_agent_instance


@pytest.mark.parametrize(
    (
        "test_id",
        "mock_articles",
        "mock_agent_results",  # 新的、更高级的数据结构，模拟Agent的返回结果
        "expected_processed_len",
        "expected_usage",
        "expected_stats",
    ),
    [
        (
            "perfect_path",  # 所有文章都成功处理
            [{"title": f"Article {i}"} for i in range(3)],
            [
                # 对应 Article 0 -> High
                (
                    {"importance": "高", "summary": "..."},  # result
                    {
                        "prompt_tokens": 25,
                        "completion_tokens": 45,
                    },  # usage
                    MOCKED_FULL_CONTENT,  # full_content
                    "high",  # importance_string
                ),
                # 对应 Article 1 -> Medium
                (
                    {"importance": "中", "summary": "..."},
                    {"prompt_tokens": 27, "completion_tokens": 47},
                    MOCKED_FULL_CONTENT,
                    "medium",
                ),
                # 对应 Article 2 -> Low
                (
                    {"importance": "低"},
                    {"prompt_tokens": 12, "completion_tokens": 22},
                    MOCKED_FULL_CONTENT,
                    "low",
                ),
            ],
            3,  # 预期处理3篇文章
            {"prompt_tokens": 64, "completion_tokens": 114},
            {"ignore": 0, "low": 1, "medium": 1, "high": 1},
        ),
        (
            "mixed_results",  # 混合成功、忽略和失败的场景
            [{"title": f"Article {i}"} for i in range(4)],
            [
                # Article 0 -> Low
                (
                    {"importance": "低"},
                    {"prompt_tokens": 10, "completion_tokens": 20},
                    MOCKED_FULL_CONTENT,
                    "low",
                ),
                # Article 1 -> Ignore
                (None, {"prompt_tokens": 5, "completion_tokens": 5}, None, "ignore"),
                # Article 2 -> Error (Agent抛出异常)
                LLMConnectionError("LLM API Error"),
                # Article 3 -> High
                (
                    {"importance": "高", "summary": "..."},
                    {"prompt_tokens": 30, "completion_tokens": 50},
                    MOCKED_FULL_CONTENT,
                    "high",
                ),
            ],
            2,  # 预期处理2篇 (Low, High)
            {"prompt_tokens": 45, "completion_tokens": 75},
            {"ignore": 1, "low": 1, "medium": 0, "high": 1},
        ),
        (
            "empty_list",
            [],
            [],
            0,
            {"prompt_tokens": 0, "completion_tokens": 0},
            {"ignore": 0, "low": 0, "medium": 0, "high": 0},
        ),
    ],
)
def test_process_single_article_coordination(
    mock_llm_processor,
    test_id,
    mock_articles,
    mock_agent_results,
    expected_processed_len,
    expected_usage,
    expected_stats,
):
    """
    测试 LLMProcessor 是否能正确地协调 ArticleAgent 并更新统计数据。
    """
    processor_instance, mock_article_agent = mock_llm_processor

    # 为模拟Agent的 process_article 方法配置side_effect，它将按顺序返回我们预设的结果
    mock_article_agent.process_article.side_effect = mock_agent_results

    processed_articles = []
    for article in mock_articles:
        try:
            # 这是我们真正要测试的方法调用
            result, usage, content = processor_instance.process_single_article(article)
            if result:
                processed_articles.append(result)
        except LLMConnectionError:
            # 这是预期的行为，当Agent抛出异常时，Processor应该允许它向上传播
            pass

    # 断言：检查最终处理的文章数量是否符合预期
    assert len(processed_articles) == expected_processed_len

    # 断言：检查统计数据是否被正确累加
    total_usage, article_stats = processor_instance.get_stat()
    assert total_usage == expected_usage
    assert article_stats == expected_stats
