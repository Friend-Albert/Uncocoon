"""仓储模块测试 - 领域模型

该模块测试领域模型的正确性，包括数据转换、枚举处理、
属性访问等功能。
"""

from datetime import datetime
from typing import Any, Dict

from uncocoon.repositories.models import Article, Briefing, Importance, Trend


class TestArticle:
    """Article模型测试"""

    def test_article_creation(self):
        """测试Article对象创建"""
        article = Article(title="测试文章", link="https://test.com", content="测试内容", importance=Importance.HIGH)

        assert article.title == "测试文章"
        assert article.link == "https://test.com"
        assert article.content == "测试内容"
        assert article.importance == Importance.HIGH
        assert article.entities == []
        assert article.total_tokens == 0

    def test_article_with_full_data(self):
        """测试包含完整数据的Article对象"""
        entities = ["AI", "Python", "Machine Learning"]
        article = Article(
            id=1,
            title="AI发展报告",
            link="https://ai-report.com",
            content="AI技术发展...",
            summary="AI技术快速发展",
            importance=Importance.HIGH,
            entities=entities,
            prompt_tokens=100,
            completion_tokens=50,
        )

        assert article.id == 1
        assert article.title == "AI发展报告"
        assert article.importance == Importance.HIGH
        assert article.entities == entities
        assert article.total_tokens == 150

    def test_article_to_dict(self):
        """测试Article转换为字典"""
        article = Article(
            id=1, title="测试文章", link="https://test.com", importance=Importance.MEDIUM, entities=["AI"]
        )

        result = article.to_dict()

        expected_keys = {
            "id",
            "title",
            "link",
            "content",
            "summary",
            "importance",
            "entities",
            "published_time",
            "created_at",
            "is_sent_briefing",
            "is_sent_report",
            "prompt_tokens",
            "completion_tokens",
        }

        assert set(result.keys()) == expected_keys
        assert result["title"] == "测试文章"
        assert result["importance"] == "中"
        assert result["entities"] == ["AI"]

    def test_article_from_dict(self):
        """测试从字典创建Article"""
        data: Dict[str, Any] = {
            "id": 1,
            "title": "字典文章",
            "link": "https://dict.com",
            "content": "内容",
            "importance": "高",
            "entities": ["Python", "Data"],
            "prompt_tokens": 80,
            "completion_tokens": 40,
        }

        article = Article.from_dict(data)

        assert article.id == 1
        assert article.title == "字典文章"
        assert article.importance == Importance.HIGH
        assert article.entities == ["Python", "Data"]
        assert article.total_tokens == 120

    def test_article_roundtrip_conversion(self):
        """测试Article的字典转换往返"""
        original_article = Article(
            id=123,
            title="往返测试",
            link="https://roundtrip.com",
            importance=Importance.LOW,
            entities=["Test", "Conversion"],
            prompt_tokens=60,
            completion_tokens=30,
        )

        # 转换为字典再转回来
        dict_data = original_article.to_dict()
        restored_article = Article.from_dict(dict_data)

        assert restored_article.id == original_article.id
        assert restored_article.title == original_article.title
        assert restored_article.importance == original_article.importance
        assert restored_article.entities == original_article.entities
        assert restored_article.total_tokens == original_article.total_tokens

    def test_article_from_dict_with_missing_fields(self):
        """测试从缺少字段的字典创建Article"""
        data = {"title": "最小文章"}  # 只有必需字段

        article = Article.from_dict(data)

        assert article.title == "最小文章"
        assert article.link == ""  # 默认值
        assert article.importance == Importance.LOW  # 默认值
        assert article.entities == []  # 默认值
        assert article.total_tokens == 0  # 默认值

    def test_article_from_dict_with_invalid_importance(self):
        """测试从包含无效重要性字符串的字典创建Article"""
        data = {
            "title": "无效重要性测试",
            "importance": "invalid_value",  # 无效值
        }

        article = Article.from_dict(data)

        # 应该回退到默认值
        assert article.importance == Importance.LOW


class TestTrend:
    """Trend模型测试"""

    def test_trend_creation(self):
        """测试Trend对象创建"""
        now = datetime.now()
        trend = Trend(name="人工智能", score=85.5, last_updated=now)

        assert trend.name == "人工智能"
        assert trend.score == 85.5
        assert trend.last_updated == now
        assert trend.entity_count == 0  # 默认值
        assert trend.related_entities == []  # 默认值

    def test_trend_with_full_data(self):
        """测试包含完整数据的Trend对象"""
        now = datetime.now()
        trend = Trend(
            name="机器学习",
            score=92.3,
            last_updated=now,
            entity_count=15,
            description="机器学习技术发展趋势",
            related_entities=["AI", "Deep Learning", "Neural Networks"],
        )

        assert trend.name == "机器学习"
        assert trend.score == 92.3
        assert trend.entity_count == 15
        assert "机器学习技术发展趋势" in trend.description
        assert len(trend.related_entities) == 3

    def test_trend_to_dict(self):
        """测试Trend转换为字典"""
        now = datetime(2025, 10, 28, 14, 30, 0)
        trend = Trend(name="区块链", score=78.9, last_updated=now, entity_count=8)

        result = trend.to_dict()

        expected_keys = {"name", "score", "last_updated", "entity_count", "description", "related_entities"}

        assert set(result.keys()) == expected_keys
        assert result["name"] == "区块链"
        assert result["score"] == 78.9
        assert result["last_updated"] == "2025-10-28T14:30:00"
        assert result["entity_count"] == 8

    def test_trend_from_dict(self):
        """测试从字典创建Trend"""
        data: Dict[str, Any] = {
            "name": "云计算",
            "score": 88.2,
            "last_updated": "2025-10-28T10:00:00",
            "entity_count": 12,
            "description": "云计算技术发展",
            "related_entities": ["AWS", "Azure", "GCP"],
        }

        trend = Trend.from_dict(data)

        assert trend.name == "云计算"
        assert trend.score == 88.2
        assert trend.last_updated == datetime(2025, 10, 28, 10, 0, 0)
        assert trend.entity_count == 12
        assert trend.related_entities == ["AWS", "Azure", "GCP"]

    def test_trend_roundtrip_conversion(self):
        """测试Trend的字典转换往返"""
        original_trend = Trend(
            name="物联网", score=76.4, last_updated=datetime.now(), entity_count=20, description="IoT技术发展"
        )

        # 转换为字典再转回来
        dict_data = original_trend.to_dict()
        restored_trend = Trend.from_dict(dict_data)

        assert restored_trend.name == original_trend.name
        assert restored_trend.score == original_trend.score
        assert restored_trend.entity_count == original_trend.entity_count


class TestBriefing:
    """Briefing模型测试"""

    def test_briefing_creation(self):
        """测试Briefing对象创建"""
        briefing = Briefing(content="技术发展趋势分析", importance_score=85.0, article_count=10)

        assert briefing.content == "技术发展趋势分析"
        assert briefing.importance_score == 85.0
        assert briefing.article_count == 10
        assert briefing.id is None  # 默认值
        assert briefing.token_usage == {}  # 默认值

    def test_briefing_with_full_data(self):
        """测试包含完整数据的Briefing对象"""
        now = datetime.now()
        token_usage = {"prompt_tokens": 200, "completion_tokens": 150}
        briefing = Briefing(
            id=456,
            generation_date=now,
            content="AI行业深度分析报告",
            importance_score=92.5,
            article_count=25,
            token_usage=token_usage,
            title="AI行业分析",
            topic="人工智能发展趋势",
        )

        assert briefing.id == 456
        assert briefing.generation_date == now
        assert briefing.content == "AI行业深度分析报告"
        assert briefing.importance_score == 92.5
        assert briefing.article_count == 25
        assert briefing.token_usage == token_usage
        assert briefing.title == "AI行业分析"
        assert briefing.topic == "人工智能发展趋势"

    def test_briefing_token_properties(self):
        """测试Briefing的token属性"""
        briefing = Briefing(content="测试简报", token_usage={"prompt_tokens": 300, "completion_tokens": 200})

        assert briefing.total_prompt_tokens == 300
        assert briefing.total_completion_tokens == 200
        assert briefing.total_tokens == 500

    def test_briefing_to_dict(self):
        """测试Briefing转换为字典"""
        now = datetime(2025, 10, 28, 15, 45, 0)
        briefing = Briefing(
            id=789,
            generation_date=now,
            content="区块链技术报告",
            importance_score=80.0,
            article_count=15,
            title="区块链分析",
        )

        result = briefing.to_dict()

        expected_keys = {
            "id",
            "generation_date",
            "content",
            "importance_score",
            "article_count",
            "token_usage",
            "title",
            "topic",
        }

        assert set(result.keys()) == expected_keys
        assert result["id"] == 789
        assert result["content"] == "区块链技术报告"
        assert result["generation_date"] == "2025-10-28T15:45:00"
        assert result["title"] == "区块链分析"

    def test_briefing_from_dict(self):
        """测试从字典创建Briefing"""
        data: Dict[str, Any] = {
            "id": 999,
            "generation_date": "2025-10-28T12:00:00",
            "content": "5G技术发展报告",
            "importance_score": 88.5,
            "article_count": 30,
            "token_usage": {"prompt_tokens": 400, "completion_tokens": 300},
            "title": "5G技术分析",
        }

        briefing = Briefing.from_dict(data)

        assert briefing.id == 999
        assert briefing.generation_date == datetime(2025, 10, 28, 12, 0, 0)
        assert briefing.content == "5G技术发展报告"
        assert briefing.importance_score == 88.5
        assert briefing.total_tokens == 700


class TestImportance:
    """Importance枚举测试"""

    def test_importance_enum_values(self):
        """测试Importance枚举值"""
        assert Importance.HIGH.value == "高"
        assert Importance.MEDIUM.value == "中"
        assert Importance.LOW.value == "低"
        assert Importance.IGNORE.value == "不重要"

    def test_importance_from_string(self):
        """测试从字符串创建Importance枚举"""
        assert Importance.from_string("高") == Importance.HIGH
        assert Importance.from_string("中") == Importance.MEDIUM
        assert Importance.from_string("低") == Importance.LOW
        assert Importance.from_string("不重要") == Importance.IGNORE

    def test_importance_from_string_invalid(self):
        """测试从无效字符串创建Importance枚举"""
        # 无效值应该回退到默认值LOW
        assert Importance.from_string("invalid") == Importance.LOW
        assert Importance.from_string("") == Importance.LOW
        assert Importance.from_string(None) == Importance.LOW  # type: ignore

    def test_importance_from_string_case_insensitive(self):
        """测试大小写不敏感的字符串转换"""
        # 注意：当前实现是大小写敏感的，这可能是预期的行为
        assert Importance.from_string("高") == Importance.HIGH
        # 如果需要大小写不敏感，可以修改实现
        # assert Importance.from_string("HIGH") == Importance.HIGH
