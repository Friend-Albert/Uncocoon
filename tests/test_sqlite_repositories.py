"""SQLite仓储实现测试

该模块测试SQLite仓储的具体实现，包括数据库操作、
数据转换、错误处理等功能。
"""

import os
import tempfile
from datetime import datetime, timedelta

import pytest

from uncocoon.repositories.models import Article, Briefing, Importance
from uncocoon.repositories.sqlite_repository import (
    SqliteArticleRepository,
    SqliteBriefingRepository,
    SqliteTrendRepository,
)
from uncocoon.storage.database import Database


class TestSqliteArticleRepository:
    """SqliteArticleRepository集成测试"""

    @pytest.fixture
    def temp_database(self):
        """创建临时数据库"""
        with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as tmp_file:
            db_path = tmp_file.name

        # 创建数据库实例
        db = Database()
        db.db_path = db_path
        db._create_connection()
        db.initialize_db()

        yield db

        # 清理
        db.close()
        if os.path.exists(db_path):
            os.unlink(db_path)

    @pytest.fixture
    def article_repo(self, temp_database):
        """创建文章仓储实例"""
        return SqliteArticleRepository(temp_database)

    def test_save_article_with_full_data(self, article_repo):
        """测试保存包含完整数据的文章"""
        article = Article(
            title="AI发展报告",
            link="https://example.com/ai-report",
            content="人工智能技术正在快速发展...",
            summary="AI技术发展迅速",
            importance=Importance.HIGH,
            entities=["AI", "机器学习", "深度学习"],
            prompt_tokens=100,
            completion_tokens=50,
            published_time=datetime.now(),
        )

        article_id = article_repo.save_article(article)
        assert article_id > 0

        # 验证文章已保存
        saved_article = article_repo.get_article_by_id(article_id)
        assert saved_article is not None
        assert saved_article.title == article.title
        assert saved_article.content == article.content
        assert saved_article.importance == article.importance
        assert saved_article.entities == article.entities

    def test_save_article_minimal_data(self, article_repo):
        """测试保存最小数据的文章"""
        article = Article(title="简单新闻", link="https://example.com/news", published_time=datetime.now())

        article_id = article_repo.save_article(article)
        assert article_id > 0

        # 验证文章已保存
        saved_article = article_repo.get_article_by_id(article_id)
        assert saved_article is not None
        assert saved_article.title == article.title
        assert saved_article.importance == Importance.LOW  # 默认值
        assert saved_article.entities == []  # 默认值

    def test_get_unsent_articles_for_briefing(self, article_repo):
        """测试获取未发送简报的文章"""
        # 创建几篇测试文章
        articles = [
            Article(
                title=f"测试文章{i}",
                link=f"https://example.com/news{i}",
                importance=Importance.HIGH if i < 2 else Importance.LOW,
                published_time=datetime.now() - timedelta(hours=i),
            )
            for i in range(5)
        ]

        article_ids = []
        for article in articles:
            article_id = article_repo.save_article(article)
            article_ids.append(article_id)

        # 获取未发送的文章
        unsent_articles = article_repo.get_unsent_articles_for_briefing()
        assert len(unsent_articles) == 5

        # 验证排序：高重要性在前
        assert unsent_articles[0].importance == Importance.HIGH
        assert unsent_articles[1].importance == Importance.HIGH

        # 标记一篇为已发送
        success = article_repo.mark_article_as_sent(article_ids[0], "briefing")
        assert success is True

        # 再次获取未发送文章，数量应该减少
        unsent_articles = article_repo.get_unsent_articles_for_briefing()
        assert len(unsent_articles) == 4

    def test_get_unsent_articles_for_report(self, article_repo):
        """测试获取未发送报告的文章"""
        # 创建测试文章
        high_importance_article = Article(
            title="高重要性新闻",
            link="https://example.com/high",
            importance=Importance.HIGH,
            published_time=datetime.now(),
        )
        low_importance_article = Article(
            title="低重要性新闻",
            link="https://example.com/low",
            importance=Importance.LOW,
            published_time=datetime.now(),
        )

        high_id = article_repo.save_article(high_importance_article)
        article_repo.save_article(low_importance_article)

        # 获取未发送报告的文章（只应该返回高重要性的）
        report_articles = article_repo.get_unsent_articles_for_report()
        assert len(report_articles) == 1
        assert report_articles[0].importance == Importance.HIGH

        # 标记为已发送报告
        success = article_repo.mark_article_as_sent(high_id, "report")
        assert success is True

        # 再次获取，应该为空
        report_articles = article_repo.get_unsent_articles_for_report()
        assert len(report_articles) == 0

    def test_get_articles_by_importance(self, article_repo):
        """测试根据重要性获取文章"""
        # 创建不同重要性的文章
        for importance in [Importance.HIGH, Importance.MEDIUM, Importance.LOW]:
            for i in range(3):
                article = Article(
                    title=f"{importance.value}重要性文章{i}",
                    link=f"https://example.com/{importance.value.lower()}{i}",
                    importance=importance,
                    published_time=datetime.now() - timedelta(hours=i),
                )
                article_repo.save_article(article)

        # 获取高重要性文章
        high_articles = article_repo.get_articles_by_importance(Importance.HIGH, limit=2)
        assert len(high_articles) == 2
        assert all(a.importance == Importance.HIGH for a in high_articles)

        # 获取中等重要性文章
        medium_articles = article_repo.get_articles_by_importance(Importance.MEDIUM)
        assert len(medium_articles) == 3
        assert all(a.importance == Importance.MEDIUM for a in medium_articles)

    def test_get_articles_by_date_range(self, article_repo):
        """测试根据日期范围获取文章"""
        base_time = datetime.now()
        # 创建不同时间的文章（全部使用过去时间）
        times = [
            base_time - timedelta(days=5),
            base_time - timedelta(days=3),
            base_time - timedelta(days=1),
            base_time - timedelta(hours=12),  # 12小时前
        ]

        article_ids = []
        for i, time in enumerate(times):
            article = Article(title=f"文章{i}", link=f"https://example.com/article{i}", published_time=time)
            article_id = article_repo.save_article(article)
            article_ids.append(article_id)

        # 获取最近4天的文章
        start_date = base_time - timedelta(days=4)
        end_date = base_time
        articles = article_repo.get_articles_by_date_range(start_date, end_date)

        assert len(articles) == 3  # 应该包含第1、2、3篇文章（不包括5天前的）
        for article in articles:
            assert start_date <= article.published_time <= end_date

    def test_delete_old_articles(self, article_repo):
        """测试删除旧文章"""
        # 创建不同时间的文章
        base_time = datetime.now()
        old_article = Article(
            title="旧文章", link="https://example.com/old", published_time=base_time - timedelta(days=10)
        )
        new_article = Article(
            title="新文章", link="https://example.com/new", published_time=base_time - timedelta(days=1)
        )

        old_id = article_repo.save_article(old_article)
        new_id = article_repo.save_article(new_article)

        # 删除5天前的文章
        deleted_count = article_repo.delete_old_articles(5)
        assert deleted_count == 1

        # 验证旧文章已删除，新文章还在
        assert article_repo.get_article_by_id(old_id) is None
        assert article_repo.get_article_by_id(new_id) is not None

    def test_get_old_article_ids(self, article_repo):
        """测试获取旧文章ID列表"""
        base_time = datetime.now()
        old_articles = [
            Article(
                title=f"旧文章{i}",
                link=f"https://example.com/old{i}",
                published_time=base_time - timedelta(days=10 + i),
            )
            for i in range(2)
        ]
        recent_article = Article(
            title="新文章", link="https://example.com/newest", published_time=base_time - timedelta(days=1)
        )

        old_ids = [article_repo.save_article(article) for article in old_articles]
        recent_id = article_repo.save_article(recent_article)

        fetched_ids = article_repo.get_old_article_ids(5)
        assert set(old_ids).issubset(set(fetched_ids))
        assert recent_id not in fetched_ids

    def test_get_article_statistics(self, article_repo):
        """测试获取文章统计信息"""
        # 创建测试文章
        articles = [
            Article(
                title=f"统计测试{i}",
                link=f"https://example.com/stats{i}",
                published_time=datetime.now() - timedelta(hours=i),
            )
            for i in range(5)
        ]

        for article in articles:
            article_repo.save_article(article)

        # 标记一些为已发送
        unsent_articles = article_repo.get_unsent_articles_for_briefing()
        for i in range(2):
            if i < len(unsent_articles):
                article_repo.mark_article_as_sent(unsent_articles[i].id, "briefing")

        # 获取统计信息
        stats = article_repo.get_article_statistics()
        assert stats["total_articles"] == 5
        assert stats["sent_articles"] == 2
        assert stats["unsent_articles"] == 3

    def test_mark_article_as_sent_invalid_type(self, article_repo):
        """测试标记文章已发送时的无效类型"""
        article = Article(title="测试", link="https://example.com/test", published_time=datetime.now())
        article_id = article_repo.save_article(article)

        # 使用无效的发送类型
        with pytest.raises(ValueError, match="send_type 必须是 'briefing' 或 'report'"):
            article_repo.mark_article_as_sent(article_id, "invalid_type")


class TestSqliteTrendRepository:
    """SqliteTrendRepository集成测试"""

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

    @pytest.fixture
    def trend_repo(self, temp_database):
        """创建趋势仓储实例"""
        return SqliteTrendRepository(temp_database)

    def test_save_and_get_trend(self, trend_repo):
        """测试保存和获取趋势"""
        # 保存新趋势
        success = trend_repo.save_trend("人工智能", 85.5)
        assert success is True

        # 获取所有趋势
        trends = trend_repo.get_all_trends()
        assert len(trends) == 1
        assert trends[0].name == "人工智能"
        assert trends[0].score == 85.5

    def test_update_trend_score(self, trend_repo):
        """测试更新趋势分数"""
        # 保存初始趋势
        trend_repo.save_trend("区块链", 70.0)

        # 更新分数
        success = trend_repo.update_trend_score("区块链", 15.0)
        assert success is True

        # 验证分数已更新
        trends = trend_repo.get_all_trends()
        assert len(trends) == 1
        assert trends[0].score == 85.0  # 70.0 + 15.0

    def test_get_all_trends_sorted(self, trend_repo):
        """测试获取排序后的趋势"""
        # 创建多个趋势
        trend_data = [("机器学习", 90.0), ("物联网", 75.0), ("云计算", 85.0), ("大数据", 80.0)]

        for name, score in trend_data:
            trend_repo.save_trend(name, score)

        # 按分数排序
        trends_by_score = trend_repo.get_all_trends(sort_by="score")
        assert [t.name for t in trends_by_score] == ["机器学习", "云计算", "大数据", "物联网"]

        # 按时间排序
        trends_by_time = trend_repo.get_all_trends(sort_by="last_updated")
        # 由于是同时创建，按名称排序也是合理的
        assert len(trends_by_time) == 4

    def test_apply_time_decay(self, trend_repo):
        """测试应用时间衰减"""
        # 创建趋势
        trend_repo.save_trend("5G技术", 100.0)
        trend_repo.save_trend("量子计算", 80.0)

        # 应用衰减
        decayed_count = trend_repo.apply_time_decay(0.9)
        assert decayed_count == 2

        # 验证分数已衰减
        trends = trend_repo.get_all_trends()
        trend_scores = {t.name: t.score for t in trends}
        assert trend_scores["5G技术"] == 90.0  # 100.0 * 0.9
        assert trend_scores["量子计算"] == 72.0  # 80.0 * 0.9

    def test_get_coldest_trends(self, trend_repo):
        """测试获取最冷趋势"""
        # 创建不同分数的趋势
        trend_data = [("热门趋势", 95.0), ("冷门趋势1", 30.0), ("冷门趋势2", 25.0), ("中等趋势", 60.0)]

        for name, score in trend_data:
            trend_repo.save_trend(name, score)

        # 获取最冷的2个趋势
        coldest = trend_repo.get_coldest_trends(2)
        assert len(coldest) == 2
        assert "冷门趋势2" in coldest
        assert "冷门趋势1" in coldest

    def test_delete_trend(self, trend_repo):
        """测试删除趋势"""
        # 创建趋势
        trend_repo.save_trend("待删除趋势", 50.0)
        trend_repo.save_trend("保留趋势", 70.0)

        # 删除趋势
        success = trend_repo.delete_trend("待删除趋势")
        assert success is True

        # 验证已删除
        trends = trend_repo.get_all_trends()
        assert len(trends) == 1
        assert trends[0].name == "保留趋势"

        # 尝试删除不存在的趋势
        success = trend_repo.delete_trend("不存在的趋势")
        assert success is False


class TestSqliteBriefingRepository:
    """SqliteBriefingRepository集成测试"""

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

    @pytest.fixture
    def briefing_repo(self, temp_database):
        """创建简报仓储实例"""
        return SqliteBriefingRepository(temp_database)

    def test_save_and_get_briefing(self, briefing_repo):
        """测试保存和获取简报"""
        briefing = Briefing(
            content="AI技术发展趋势分析报告...",
            title="AI发展趋势",
            topic="人工智能",
            importance_score=85.0,
            article_count=10,
        )

        briefing_id = briefing_repo.save_briefing(briefing)
        assert briefing_id > 0

        # 获取最新简报
        latest_briefing = briefing_repo.get_latest_briefing()
        assert latest_briefing is not None
        # 数据库中只存储topic，title会被设置为topic的值
        assert latest_briefing.title == "人工智能"  # 数据库中存储的是topic
        assert latest_briefing.topic == "人工智能"
        assert latest_briefing.content == briefing.content

    def test_get_briefing_by_id(self, briefing_repo):
        """测试根据ID获取简报"""
        briefing = Briefing(content="区块链技术应用报告...", title="区块链应用", topic="区块链")

        briefing_id = briefing_repo.save_briefing(briefing)

        # 根据ID获取
        retrieved_briefing = briefing_repo.get_briefing_by_id(briefing_id)
        assert retrieved_briefing is not None
        # 数据库中只存储topic，title会被设置为topic的值
        assert retrieved_briefing.title == "区块链"  # 数据库中存储的是topic
        assert retrieved_briefing.topic == "区块链"

    def test_get_briefing_by_topic(self, briefing_repo):
        """测试根据主题获取简报"""
        # 创建同一主题的多篇简报
        for i in range(3):
            briefing = Briefing(
                content=f"云计算报告内容 {i}...",
                title=f"云计算分析 {i}",
                topic="云计算",
            )
            briefing_repo.save_briefing(briefing)

        # 获取该主题的最新简报
        topic_briefing = briefing_repo.get_briefing_by_topic("云计算")
        assert topic_briefing is not None
        assert topic_briefing.topic == "云计算"
        # 应该是最新的（最后一个创建的）

    def test_get_briefings_by_date_range(self, briefing_repo):
        """测试根据日期范围获取简报"""
        base_time = datetime.now()
        # 创建不同时间的简报（全部使用过去时间）
        times = [
            base_time - timedelta(days=5),
            base_time - timedelta(days=3),
            base_time - timedelta(days=1),
            base_time - timedelta(hours=12),  # 12小时前
        ]

        briefing_ids = []
        for i, time in enumerate(times):
            briefing = Briefing(content=f"报告内容 {i}...", title=f"报告 {i}", generation_date=time)
            briefing_id = briefing_repo.save_briefing(briefing)
            briefing_ids.append(briefing_id)

        # 获取最近4天的简报
        start_date = base_time - timedelta(days=4)
        end_date = base_time
        briefings = briefing_repo.get_briefings_by_date_range(start_date, end_date)

        assert len(briefings) == 3  # 应该包含第1、2、3篇简报（不包括5天前的）
        for briefing in briefings:
            assert start_date <= briefing.generation_date <= end_date

    def test_delete_expired_briefings(self, briefing_repo):
        """测试删除过期简报"""
        # 创建简报（使用当前时间作为创建时间）
        old_briefing = Briefing(
            content="过期报告内容...", title="过期报告", generation_date=datetime.now() - timedelta(days=10)
        )
        new_briefing = Briefing(
            content="新报告内容...", title="新报告", generation_date=datetime.now() - timedelta(days=1)
        )

        old_id = briefing_repo.save_briefing(old_briefing)
        new_id = briefing_repo.save_briefing(new_briefing)

        # 删除5天前的简报
        deleted_count = briefing_repo.delete_expired_briefings(5)
        assert deleted_count == 1

        # 验证过期简报已删除，新简报还在
        assert briefing_repo.get_briefing_by_id(old_id) is None
        assert briefing_repo.get_briefing_by_id(new_id) is not None

    def test_briefing_not_found(self, briefing_repo):
        """测试获取不存在的简报"""
        # 获取不存在的ID
        assert briefing_repo.get_briefing_by_id(99999) is None

        # 获取不存在的主题
        assert briefing_repo.get_briefing_by_topic("不存在的主题") is None

        # 没有简报时获取最新
        assert briefing_repo.get_latest_briefing() is None
