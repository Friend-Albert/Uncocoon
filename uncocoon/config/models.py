"""配置数据模型定义

该模块使用Pydantic定义了所有配置项的数据模型，提供类型安全和验证功能。
每个配置类都包含相应的验证规则，确保配置的正确性。
"""

from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field, validator


class DatabaseConfig(BaseModel):
    """数据库配置"""

    db_path: str = "./data/important.db"
    dedup_path: str = "./data/dedup.db"


class LancedbConfig(BaseModel):
    """LanceDB向量数据库配置"""

    path: str = "./lancedb_db"
    collection_name: str = "articles"


class LLMConfig(BaseModel):
    """大语言模型配置"""

    api_key: str = Field(..., min_length=1)
    base_url: str = Field(..., min_length=1)
    model_name: str = Field(..., min_length=1)

    @validator("api_key")
    def validate_api_key(cls, v):
        if v == "YOUR_TEXT_MODEL_API_KEY":
            raise ValueError("请替换真实的文本模型API密钥")
        return v


class EmbeddingConfig(BaseModel):
    """向量模型配置"""

    api_key: str = Field(..., min_length=1)
    base_url: str = Field(..., min_length=1)
    model_name: str = Field(..., min_length=1)
    embedding_dim: int = Field(..., gt=0, le=10000)

    @validator("api_key")
    def validate_api_key(cls, v):
        if v == "YOUR_EMBEDDING_MODEL_API_KEY":
            raise ValueError("请替换真实的嵌入模型API密钥")
        return v


class SchedulerConfig(BaseModel):
    """定时任务配置"""

    fetch_interval_minutes: int = Field(45, gt=0, le=1440)
    log_interval_minutes: int = Field(90, gt=0, le=1440)
    briefing_times: List[str] = ["07:30", "12:30", "21:00"]

    @validator("briefing_times")
    def validate_briefing_times(cls, v):
        for time_str in v:
            try:
                hour, minute = map(int, time_str.split(":"))
                if not (0 <= hour <= 23 and 0 <= minute <= 59):
                    raise ValueError(f"无效时间格式: {time_str}")
            except (ValueError, AttributeError):
                raise ValueError(f"时间格式应为 HH:MM，got: {time_str}")
        return v


class NotifierConfig(BaseModel):
    """通知配置"""

    feishu_webhook_url: Optional[str] = None
    feishu_signing_secret: Optional[str] = None


class CostConfig(BaseModel):
    """成本配置"""

    costs: Dict[str, Dict[str, float]] = {}


class AppConfig(BaseModel):
    """应用程序主配置"""

    rss_feeds: List[str] = Field(..., min_length=1)
    filter_keywords: List[str] = []
    text_model: LLMConfig
    tavily_api_key: str = Field(..., min_length=1)
    embedding_model: EmbeddingConfig
    database: DatabaseConfig = DatabaseConfig()
    lancedb: LancedbConfig = LancedbConfig()
    deduplication_db: Dict[str, Any] = {"path": "./data/dedup.db", "retention_days": 7}
    scheduler: SchedulerConfig = SchedulerConfig()
    notifier: NotifierConfig = NotifierConfig()
    costs: Optional[CostConfig] = None

    @validator("filter_keywords", pre=True, always=True)
    def handle_none_filter_keywords(cls, v):
        """处理filter_keywords为None的情况"""
        if v is None:
            return []
        return v

    @validator("tavily_api_key")
    def validate_tavily_key(cls, v):
        if v == "YOUR_TAVILY_API_KEY":
            raise ValueError("请替换真实的Tavily API密钥")
        return v

    @validator("rss_feeds")
    def validate_rss_feeds(cls, v):
        invalid_feeds = [feed for feed in v if not feed.startswith(("http://", "https://"))]
        if invalid_feeds:
            raise ValueError(f"无效的RSS URL: {invalid_feeds}")
        return v
