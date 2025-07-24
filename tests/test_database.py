# tests/test_database.py

from datetime import datetime, timedelta
from unittest.mock import MagicMock

from uncocoon.database import Database


def test_database_operations(tmp_path):
    """
    对 Database 模块的核心功能进行全面的单元测试。
    """
    # 1. 准备 (Arrange)
    db_path = tmp_path / "test_main.db"
    mock_config_manager = MagicMock()
    # 让模拟的 get 方法返回包含临时数据库路径的字典
    mock_config_manager.get.return_value = {"db_path": str(db_path)}

    # 2. 执行与验证 (阶段一): 初始化
    # 通过依赖注入传入模拟的 config_manager
    db = Database(config_manager=mock_config_manager)
    assert db_path.exists()

    # 3. 执行与验证 (阶段二): 保存和获取文章
    article_data_1 = {
        "title": "Test Article 1",
        "link": "http://example.com/1",
        "published_date": datetime.now(),
    }
    llm_result_1 = {
        "importance": "高",
        "summary": "Summary 1",
        "entities": ["AI", "Test"],
    }
    usage_data_1 = {"prompt_tokens": 100, "completion_tokens": 50}
    full_content_1 = "Full content of article 1."

    # 保存第一篇文章
    article_id_1 = db.save_processed_article(
        article_data_1, llm_result_1, usage_data_1, full_content_1
    )
    assert article_id_1 is not None

    # 验证文章是否存在
    assert db.article_exists(article_data_1["link"]) is True

    # 验证统计数据
    stats = db.get_article_stats()
    assert stats["total_articles"] == 1
    assert stats["sent_articles"] == 0
    assert stats["unsent_articles"] == 1

    # 获取未发送的文章
    unsent_articles = db.get_unsent_articles_for_briefing()
    assert len(unsent_articles) == 1
    assert unsent_articles[0]["title"] == "Test Article 1"
    assert unsent_articles[0]["importance"] == "高"

    # 4. 执行与验证 (阶段三): 标记为已发送
    db.mark_article_as_sent(article_id_1, "briefing")
    stats_after_sent = db.get_article_stats()
    assert stats_after_sent["sent_articles"] == 1
    assert stats_after_sent["unsent_articles"] == 0

    # 再次获取未发送文章，应该为空
    assert len(db.get_unsent_articles_for_briefing()) == 0

    # 5. 执行与验证 (阶段四): 保存分析报告
    report_id = db.save_analysis_report(
        "Test Topic", "This is a test report.", [article_id_1]
    )
    assert report_id is not None

    # 6. 执行与验证 (阶段五): 删除旧文章
    # 手动插入一篇旧文章
    article_data_2 = {
        "title": "Old Article",
        "link": "http://example.com/old",
        "published_date": datetime.now() - timedelta(days=5),
    }
    db.save_processed_article(article_data_2, llm_result_1, usage_data_1, "Old content")
    assert db.get_article_stats()["total_articles"] == 2

    # 删除超过3天的文章
    db.delete_old_articles(days=3)
    assert db.get_article_stats()["total_articles"] == 1
    assert db.article_exists(article_data_2["link"]) is False

    # 7. 清理
    db.close()
