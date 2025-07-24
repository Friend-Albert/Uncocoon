# tests/test_data_fetcher.py

import unittest
from datetime import datetime
from unittest.mock import MagicMock, patch

from uncocoon.data_fetcher import DataFetcher


def test_get_new_articles_with_all_filters():
    """
    对 DataFetcher.get_new_articles 方法进行全面的单元测试。

    本测试将验证以下核心逻辑：
    1. 对模拟返回的RSS源进行正确的解析。
    2. 对文章内容中的HTML标签进行清洗。
    3. 基于关键词的过滤功能。
    4. 数据库去重和本次运行中去重的双重去重逻辑。
    """
    # 1. 准备 (Arrange): 准备所有需要的模拟对象和伪造数据

    # 伪造一个 DeduplicationDB 对象。我们不关心它的内部实现，
    # 只关心它的 link_exists 方法返回什么。
    mock_dedup_db = MagicMock()
    # 使用 side_effect 可以模拟更复杂的行为：当传入特定链接时返回True。
    mock_dedup_db.link_exists.side_effect = (
        lambda link: link == "http://example.com/already-exists"
    )

    # 伪造一个配置字典，模拟从 config_manager 中获取的配置
    mock_config_data = {
        "rss_feeds": ["http://fake-rss.com/feed"],
        "filter_keywords": ["AI", "Agent"],  # 我们只关心包含这两个词的文章
    }

    # 伪造 feedparser.parse 方法将要返回的数据结构。
    # 这份数据包含了多种情况的文章，用于测试所有逻辑分支。
    fake_feed_data = {
        "bozo": 0,  # bozo=0 意味着RSS源格式良好
        "feed": {"title": "Fake AI News"},
        "entries": [
            # 文章1: 正常文章，应该被成功获取
            {
                "title": "New <b>AI Agent</b> Released",  # 包含HTML标签，需要被清洗
                "link": "http://example.com/new-ai-agent",
                "summary": "A summary about the new AI agent.",
                "description": "A description about the new AI agent.",
                "published_parsed": datetime(2025, 7, 22).timetuple(),
            },
            # 文章2: 因不含关键词，应该被过滤掉
            {
                "title": "Market Update",
                "link": "http://example.com/market-update",
                "summary": "A summary about the market.",
                "description": "A description about the market.",
                "published_parsed": datetime(2025, 7, 22).timetuple(),
            },
            # 文章3: 因链接已存在于数据库中，应该被去重过滤掉
            {
                "title": "Another AI Article",
                "link": "http://example.com/already-exists",
                "summary": "This article link already exists in the db.",
                "description": "This article link already exists in the db.",
                "published_parsed": datetime(2025, 7, 22).timetuple(),
            },
            # 文章4: 链接与文章1重复，应该被“本次运行去重”逻辑过滤掉
            {
                "title": "New AI Agent Released (Duplicate)",
                "link": "http://example.com/new-ai-agent",
                "summary": "A duplicate summary.",
                "description": "A duplicate description.",
                "published_parsed": datetime(2025, 7, 22).timetuple(),
            },
        ],
    }

    # 使用 patch 作为上下文管理器，可以同时模拟多个外部依赖
    with (
        patch("uncocoon.data_fetcher.get_config_manager") as mock_get_config_manager,
        patch("uncocoon.data_fetcher.requests.get") as mock_requests_get,
        patch("uncocoon.data_fetcher.feedparser.parse") as mock_feedparser_parse,
    ):
        mock_config_manager_instance = MagicMock()
        mock_get_config_manager.return_value = mock_config_manager_instance
        mock_config_manager_instance.get.side_effect = (
            lambda key, default=None: mock_config_data.get(key, default)
        )

        mock_response = MagicMock()
        mock_response.content = b"fake rss content"
        mock_response.encoding = "utf-8"
        mock_requests_get.return_value = mock_response

        # 创建一个更逼真的 feed mock 对象，而不仅仅是一个字典
        mock_feed_object = MagicMock()
        mock_feed_object.bozo = 0
        mock_feed_object.feed = fake_feed_data["feed"]
        mock_feed_object.entries = fake_feed_data["entries"]
        mock_feedparser_parse.return_value = mock_feed_object

        # 2. 执行 (Act): 实例化 DataFetcher 并调用被测试的方法
        data_fetcher = DataFetcher(deduplication_db=mock_dedup_db)
        new_articles = data_fetcher.get_new_articles()

        # 3. 验证 (Assert): 验证结果是否符合预期，以及模拟对象是否被正确调用

        # 在我们精心设计的测试数据下，只有第1篇文章能通过所有考验
        assert len(new_articles) == 1

        # 仔细检查这篇留存下来的文章的内容
        article = new_articles[0]
        assert article["title"] == "New AI Agent Released"  # 验证HTML标签是否被成功清洗
        assert article["link"] == "http://example.com/new-ai-agent"
        assert article["summary"] == "A summary about the new AI agent."
        assert isinstance(article["published_date"], datetime)

        # 验证我们的模拟对象是否被如期调用
        mock_config_manager_instance.get.assert_any_call("rss_feeds", [])
        mock_requests_get.assert_called_once_with(
            "http://fake-rss.com/feed",
            headers=unittest.mock.ANY,  # 我们不关心headers的具体内容，只确认它被调用了
            timeout=10,
        )
        mock_feedparser_parse.assert_called_once()

        # 验证去重数据库的检查逻辑
        # 它应该被调用了2次（文章2被关键词过滤，文章4被运行内去重，都不会调用它）
        assert mock_dedup_db.link_exists.call_count == 2
        mock_dedup_db.link_exists.assert_any_call("http://example.com/new-ai-agent")
        mock_dedup_db.link_exists.assert_any_call("http://example.com/already-exists")
