"""配置系统增强功能测试

测试 Pydantic V2 升级后的新功能和验证逻辑。
"""

from datetime import time

import pytest

from uncocoon.config.models import (
    AppConfig,
    CostConfig,
    DatabaseConfig,
    EmbeddingConfig,
    LancedbConfig,
    LLMConfig,
    NotifierConfig,
    SchedulerConfig,
)


class TestDatabaseConfig:
    """测试数据库配置"""

    def test_valid_db_paths(self):
        """测试有效的数据库路径"""
        config = DatabaseConfig(db_path="./test.db", dedup_path="./test.sqlite")
        assert config.db_path == "./test.db"
        assert config.dedup_path == "./test.sqlite"

    def test_invalid_db_extensions(self):
        """测试无效的数据库文件扩展名"""
        with pytest.raises(ValueError, match="数据库文件路径必须以"):
            DatabaseConfig(db_path="./test.txt")

    def test_whitespace_stripping(self):
        """测试空白字符自动去除"""
        config = DatabaseConfig(db_path="  ./test.db  ")
        assert config.db_path == "./test.db"


class TestLancedbConfig:
    """测试 LanceDB 配置"""

    def test_valid_collection_names(self):
        """测试有效的集合名称"""
        config = LancedbConfig(collection_name="articles_v1")
        assert config.collection_name == "articles_v1"

    def test_invalid_collection_names(self):
        """测试无效的集合名称"""
        with pytest.raises(ValueError, match="集合名称只能包含"):
            LancedbConfig(collection_name="articles@v1")

    def test_empty_path(self):
        """测试空路径"""
        with pytest.raises(ValueError, match="LanceDB路径不能为空"):
            LancedbConfig(path="   ")


class TestSchedulerConfig:
    """测试调度器配置"""

    def test_valid_briefing_times(self):
        """测试有效的简报时间"""
        config = SchedulerConfig(briefing_times=["08:30", "14:00"])
        assert config.briefing_times == ["08:30", "14:00"]

    def test_time_format_standardization(self):
        """测试时间格式标准化"""
        config = SchedulerConfig(briefing_times=["8:30", "14:0"])
        assert config.briefing_times == ["08:30", "14:00"]

    def test_duplicate_time_removal(self):
        """测试重复时间去除"""
        config = SchedulerConfig(briefing_times=["08:30", "14:00", "08:30"])
        assert config.briefing_times == ["08:30", "14:00"]

    def test_empty_briefing_times(self):
        """测试空的简报时间"""
        with pytest.raises(ValueError, match="至少需要配置一个简报时间"):
            SchedulerConfig(briefing_times=[])

    def test_invalid_time_format(self):
        """测试无效的时间格式"""
        with pytest.raises(ValueError, match="时间格式应为 HH:MM"):
            SchedulerConfig(briefing_times=["25:00"])

    def test_get_time_objects(self):
        """测试获取时间对象"""
        config = SchedulerConfig(briefing_times=["08:30", "14:00"])
        time_objects = config.get_briefing_times_as_time_objects()
        assert time_objects == [time(8, 30), time(14, 0)]


class TestNotifierConfig:
    """测试通知配置"""

    def test_valid_feishu_url(self):
        """测试有效的飞书URL"""
        config = NotifierConfig(feishu_webhook_url="https://open.feishu.cn/webhook/test")
        assert config.feishu_webhook_url == "https://open.feishu.cn/webhook/test"

    def test_invalid_webhook_url(self):
        """测试无效的Webhook URL"""
        with pytest.raises(ValueError, match="Webhook URL 必须是有效的"):
            NotifierConfig(feishu_webhook_url="https://example.com/webhook")

    def test_none_webhook_url(self):
        """测试None的Webhook URL"""
        config = NotifierConfig(feishu_webhook_url=None)
        assert config.feishu_webhook_url is None


class TestCostConfig:
    """测试成本配置"""

    def test_valid_costs(self):
        """测试有效的成本配置"""
        costs_data = {"gpt-3.5-turbo": {"input_tokens": 0.001, "output_tokens": 0.002}}
        config = CostConfig(costs=costs_data)
        assert config.costs == costs_data

    def test_negative_costs(self):
        """测试负数成本"""
        costs_data = {"gpt-3.5-turbo": {"input_tokens": -0.001, "output_tokens": 0.002}}
        with pytest.raises(ValueError, match="成本必须是非负数"):
            CostConfig(costs=costs_data)

    def test_get_model_cost(self):
        """测试获取模型成本"""
        config = CostConfig(costs={"gpt-3.5-turbo": {"input_tokens": 0.001, "output_tokens": 0.002}})
        assert config.get_model_cost("gpt-3.5-turbo", "input_tokens") == 0.001
        assert config.get_model_cost("gpt-4", "input_tokens") is None

    def test_set_model_cost(self):
        """测试设置模型成本"""
        config = CostConfig()
        config.set_model_cost("gpt-3.5-turbo", "input_tokens", 0.001)
        assert config.get_model_cost("gpt-3.5-turbo", "input_tokens") == 0.001


class TestAppConfig:
    """测试应用主配置"""

    def test_invalid_rss_feeds(self):
        """测试无效的RSS订阅源"""
        with pytest.raises(ValueError, match="无效的RSS URL"):
            AppConfig(
                rss_feeds=["invalid-url"],
                text_model=LLMConfig(
                    api_key="test_key", base_url="https://api.openai.com/v1", model_name="gpt-3.5-turbo"
                ),
                tavily_api_key="test_tavily_key",
                embedding_model=EmbeddingConfig(
                    api_key="test_key",
                    base_url="https://api.openai.com/v1",
                    model_name="text-embedding-ada-002",
                    embedding_dim=1536,
                ),
            )

    def test_duplicate_rss_feeds(self):
        """测试重复的RSS订阅源"""
        with pytest.raises(ValueError, match="RSS订阅源不能重复"):
            AppConfig(
                rss_feeds=["https://example.com/feed", "https://example.com/feed"],
                text_model=LLMConfig(
                    api_key="test_key", base_url="https://api.openai.com/v1", model_name="gpt-3.5-turbo"
                ),
                tavily_api_key="test_tavily_key",
                embedding_model=EmbeddingConfig(
                    api_key="test_key",
                    base_url="https://api.openai.com/v1",
                    model_name="text-embedding-ada-002",
                    embedding_dim=1536,
                ),
            )

    def test_helper_methods(self):
        """测试辅助方法"""
        config = AppConfig(
            rss_feeds=["https://example.com/feed1", "https://example.com/feed2"],
            filter_keywords=["test", "example"],
            text_model=LLMConfig(api_key="test_key", base_url="https://api.openai.com/v1", model_name="gpt-3.5-turbo"),
            tavily_api_key="test_tavily_key",
            embedding_model=EmbeddingConfig(
                api_key="test_key",
                base_url="https://api.openai.com/v1",
                model_name="text-embedding-ada-002",
                embedding_dim=1536,
            ),
            scheduler=SchedulerConfig(briefing_times=["08:30", "14:00", "20:00"]),
            notifier=NotifierConfig(feishu_webhook_url="https://open.feishu.cn/webhook/test"),
        )

        assert config.get_rss_feeds_count() == 2
        assert config.get_filtered_keywords_count() == 2
        assert config.has_notifier_config() is True
        assert config.get_briefing_schedule_count() == 3

    def test_none_filter_keywords_handling(self):
        """测试None过滤关键词处理"""
        # 模拟从YAML加载的数据，其中filter_keywords为None
        config_data = {
            "rss_feeds": ["https://example.com/feed"],
            "filter_keywords": None,
            "text_model": {
                "api_key": "test_key",
                "base_url": "https://api.openai.com/v1",
                "model_name": "gpt-3.5-turbo",
            },
            "tavily_api_key": "test_tavily_key",
            "embedding_model": {
                "api_key": "test_key",
                "base_url": "https://api.openai.com/v1",
                "model_name": "text-embedding-ada-002",
                "embedding_dim": 1536,
            },
        }

        config = AppConfig(**config_data)
        assert config.filter_keywords == []

    def test_extra_fields_forbidden(self):
        """测试禁止额外字段"""
        config_data = {
            "rss_feeds": ["https://example.com/feed"],
            "filter_keywords": [],
            "text_model": {
                "api_key": "test_key",
                "base_url": "https://api.openai.com/v1",
                "model_name": "gpt-3.5-turbo",
            },
            "tavily_api_key": "test_tavily_key",
            "embedding_model": {
                "api_key": "test_key",
                "base_url": "https://api.openai.com/v1",
                "model_name": "text-embedding-ada-002",
                "embedding_dim": 1536,
            },
            "unknown_field": "should_not_exist",
        }

        with pytest.raises(ValueError):
            AppConfig(**config_data)
