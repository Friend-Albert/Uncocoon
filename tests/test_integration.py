"""系统集成测试

测试系统各组件之间的集成，验证仓储模式与现有代码的正确集成。
"""

import os
import tempfile
from datetime import datetime, timedelta

import pytest

from uncocoon.repositories.factory import RepositoryFactory
from uncocoon.repositories.models import Article, Briefing, Importance
from uncocoon.storage.database import Database


class TestRepositoryIntegration:
    """仓储模式与现有系统的集成测试"""

    @pytest.fixture
    def temp_database(self):
        """创建临时数据库"""
        with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as tmp_file:
            db_path = tmp_file.name

        db = Database()
        db.db_path = db_path
        db._create_connection()
        db.initialize_db()

        yield db

        db.close()
        if os.path.exists(db_path):
            os.unlink(db_path)

    def test_article_storage_and_retrieval_flow(self, temp_database):
        """测试文章存储和检索的完整流程"""
        # 创建仓储实例
        article_repo = RepositoryFactory.create_article_repository(temp_database)

        # 创建测试文章
        article = Article(
            title="测试文章标题",
            link="https://example.com/test-article",
            content="这是完整的文章内容...",
            summary="这是测试文章的摘要",
            importance=Importance.HIGH,
            entities=["人工智能", "机器学习"],
            published_time=datetime.now(),
            prompt_tokens=100,
            completion_tokens=50,
        )

        # 存储文章
        article_id = article_repo.save_article(article)
        assert article_id is not None
        assert article_id > 0

        # 通过仓储检索文章
        retrieved_article = article_repo.get_article_by_id(article_id)
        assert retrieved_article is not None
        assert retrieved_article.title == "测试文章标题"
        assert retrieved_article.importance == Importance.HIGH
        assert retrieved_article.entities == ["人工智能", "机器学习"]

    def test_trend_management_flow(self, temp_database):
        """测试趋势管理流程"""
        # 创建仓储实例
        trend_repo = RepositoryFactory.create_trend_repository(temp_database)

        # 添加一些趋势
        trends_data = [("人工智能", 85.0), ("区块链", 70.0), ("物联网", 60.0)]

        for name, score in trends_data:
            success = trend_repo.save_trend(name, score)
            assert success is True

        # 获取所有趋势
        all_trends = trend_repo.get_all_trends()
        assert len(all_trends) == 3

        # 验证排序（按分数降序）
        assert all_trends[0].name == "人工智能"
        assert all_trends[0].score == 85.0

        # 更新趋势分数
        trend_repo.update_trend_score("区块链", 20.0)
        updated_trends = trend_repo.get_all_trends()

        blockchain_trend = next(t for t in updated_trends if t.name == "区块链")
        assert blockchain_trend.score == 90.0  # 70.0 + 20.0

    def test_briefing_storage_flow(self, temp_database):
        """测试简报存储流程"""
        # 创建仓储实例
        briefing_repo = RepositoryFactory.create_briefing_repository(temp_database)

        briefing = Briefing(
            content="人工智能技术发展简报...",
            title="AI技术发展简报",
            topic="人工智能",
            importance_score=88.0,
            article_count=5,
            generation_date=datetime.now(),
        )

        # 存储简报
        briefing_id = briefing_repo.save_briefing(briefing)
        assert briefing_id is not None
        assert briefing_id > 0

        # 检索简报
        retrieved_briefing = briefing_repo.get_briefing_by_id(briefing_id)
        assert retrieved_briefing is not None
        assert retrieved_briefing.topic == "人工智能"
        assert retrieved_briefing.content == "人工智能技术发展简报..."

        # 按主题检索
        topic_briefing = briefing_repo.get_briefing_by_topic("人工智能")
        assert topic_briefing is not None
        assert topic_briefing.id == briefing_id

    def test_article_marking_workflow(self, temp_database):
        """测试文章标记工作流程"""
        # 创建仓储实例
        article_repo = RepositoryFactory.create_article_repository(temp_database)

        # 创建并保存高重要性文章
        article = Article(
            title="高重要性新闻",
            link="https://example.com/high-importance",
            importance=Importance.HIGH,
            published_time=datetime.now(),
            content="重要新闻内容...",
        )

        article_id = article_repo.save_article(article)

        # 获取未发送简报的文章
        unsent_briefing_articles = article_repo.get_unsent_articles_for_briefing()
        assert len(unsent_briefing_articles) == 1
        assert unsent_briefing_articles[0].id == article_id

        # 获取未发送报告的文章
        unsent_report_articles = article_repo.get_unsent_articles_for_report()
        assert len(unsent_report_articles) == 1
        assert unsent_report_articles[0].id == article_id

        # 标记为已发送简报
        success = article_repo.mark_article_as_sent(article_id, "briefing")
        assert success is True

        # 再次检查，简报文章应该没有了
        remaining_briefing_articles = article_repo.get_unsent_articles_for_briefing()
        assert len(remaining_briefing_articles) == 0

        # 但报告文章仍然存在（因为只标记了简报）
        remaining_report_articles = article_repo.get_unsent_articles_for_report()
        assert len(remaining_report_articles) == 1

    def test_error_handling_in_repositories(self, temp_database):
        """测试仓储的错误处理"""
        # 创建仓储实例
        article_repo = RepositoryFactory.create_article_repository(temp_database)
        briefing_repo = RepositoryFactory.create_briefing_repository(temp_database)

        # 测试获取不存在的文章
        non_existent_article = article_repo.get_article_by_id(99999)
        assert non_existent_article is None

        # 测试获取不存在的简报
        non_existent_briefing = briefing_repo.get_briefing_by_id(99999)
        assert non_existent_briefing is None

        # 测试获取不存在的主题简报
        non_existent_topic_briefing = briefing_repo.get_briefing_by_topic("不存在的主题")
        assert non_existent_topic_briefing is None

    def test_repository_factory_integration(self, temp_database):
        """测试仓储工厂的集成"""
        # 使用工厂创建各种仓储
        article_repo = RepositoryFactory.create_article_repository(temp_database)
        trend_repo = RepositoryFactory.create_trend_repository(temp_database)
        briefing_repo = RepositoryFactory.create_briefing_repository(temp_database)

        # 验证仓储类型
        from uncocoon.repositories.sqlite_repository import (
            SqliteArticleRepository,
            SqliteBriefingRepository,
            SqliteTrendRepository,
        )

        assert isinstance(article_repo, SqliteArticleRepository)
        assert isinstance(trend_repo, SqliteTrendRepository)
        assert isinstance(briefing_repo, SqliteBriefingRepository)

        # 验证仓储功能
        test_article = Article(
            title="工厂测试文章", link="https://example.com/factory-test", published_time=datetime.now()
        )

        article_id = article_repo.save_article(test_article)
        assert article_id > 0

        retrieved_article = article_repo.get_article_by_id(article_id)
        assert retrieved_article is not None
        assert retrieved_article.title == "工厂测试文章"

    def test_database_cleanup_operations(self, temp_database):
        """测试数据库清理操作"""
        # 创建仓储实例
        article_repo = RepositoryFactory.create_article_repository(temp_database)
        briefing_repo = RepositoryFactory.create_briefing_repository(temp_database)

        # 创建不同时间的文章
        base_time = datetime.now()
        old_article = Article(
            title="旧文章", link="https://example.com/old", published_time=base_time - timedelta(days=10)
        )
        new_article = Article(
            title="新文章", link="https://example.com/new", published_time=base_time - timedelta(days=1)
        )

        article_repo.save_article(old_article)
        article_repo.save_article(new_article)

        # 删除5天前的文章
        deleted_count = article_repo.delete_old_articles(5)
        assert deleted_count == 1

        # 创建不同时间的简报
        old_briefing = Briefing(
            content="过期简报...", title="过期简报", topic="测试", generation_date=base_time - timedelta(days=10)
        )
        new_briefing = Briefing(
            content="新简报...", title="新简报", topic="测试", generation_date=base_time - timedelta(days=1)
        )

        briefing_repo.save_briefing(old_briefing)
        briefing_repo.save_briefing(new_briefing)

        # 删除5天前的简报
        deleted_briefings = briefing_repo.delete_expired_briefings(5)
        assert deleted_briefings == 1
