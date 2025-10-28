"""配置数据模型定义

该模块使用Pydantic V2定义了所有配置项的数据模型，提供类型安全和验证功能。
每个配置类都包含相应的验证规则，确保配置的正确性。
"""

from datetime import time
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator


class DatabaseConfig(BaseModel):
    """数据库配置"""

    model_config = ConfigDict(str_strip_whitespace=True)

    db_path: str = Field(default="./data/important.db", description="主数据库文件路径")
    dedup_path: str = Field(default="./data/dedup.db", description="去重数据库文件路径")

    @field_validator("db_path", "dedup_path")
    @classmethod
    def validate_db_path(cls, v: str) -> str:
        if not v.endswith((".db", ".sqlite", ".sqlite3")):
            raise ValueError("数据库文件路径必须以 .db、.sqlite 或 .sqlite3 结尾")
        return v


class LancedbConfig(BaseModel):
    """LanceDB向量数据库配置"""

    model_config = ConfigDict(str_strip_whitespace=True)

    path: str = Field(default="./lancedb_db", description="LanceDB数据库路径")
    collection_name: str = Field(default="articles", description="集合名称")

    @field_validator("path")
    @classmethod
    def validate_path(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("LanceDB路径不能为空")
        return v

    @field_validator("collection_name")
    @classmethod
    def validate_collection_name(cls, v: str) -> str:
        if not v.replace("_", "").replace("-", "").isalnum():
            raise ValueError("集合名称只能包含字母、数字、下划线和连字符")
        return v


class LLMConfig(BaseModel):
    """大语言模型配置"""

    api_key: str = Field(..., min_length=1)
    base_url: str = Field(..., min_length=1)
    model_name: str = Field(..., min_length=1)

    @field_validator("api_key")
    @classmethod
    def validate_api_key(cls, v: str) -> str:
        if v == "YOUR_TEXT_MODEL_API_KEY":
            raise ValueError("请替换真实的文本模型API密钥")
        return v


class EmbeddingConfig(BaseModel):
    """向量模型配置"""

    api_key: str = Field(..., min_length=1)
    base_url: str = Field(..., min_length=1)
    model_name: str = Field(..., min_length=1)
    embedding_dim: int = Field(..., gt=0, le=10000)

    @field_validator("api_key")
    @classmethod
    def validate_api_key(cls, v: str) -> str:
        if v == "YOUR_EMBEDDING_MODEL_API_KEY":
            raise ValueError("请替换真实的嵌入模型API密钥")
        return v


class SchedulerConfig(BaseModel):
    """定时任务配置"""

    model_config = ConfigDict(str_strip_whitespace=True)

    fetch_interval_minutes: int = Field(default=45, gt=0, le=1440, description="抓取间隔（分钟）")
    log_interval_minutes: int = Field(default=90, gt=0, le=1440, description="日志间隔（分钟）")
    briefing_times: List[str] = Field(default=["07:30", "12:30", "21:00"], description="简报发送时间列表")

    @field_validator("briefing_times")
    @classmethod
    def validate_briefing_times(cls, v: List[str]) -> List[str]:
        if not v:
            raise ValueError("至少需要配置一个简报时间")

        unique_times = set()
        for time_str in v:
            try:
                hour, minute = map(int, time_str.split(":"))
                if not (0 <= hour <= 23 and 0 <= minute <= 59):
                    raise ValueError(f"无效时间格式: {time_str}")

                # 转换为标准格式
                formatted_time = f"{hour:02d}:{minute:02d}"
                unique_times.add(formatted_time)
            except (ValueError, AttributeError):
                raise ValueError(f"时间格式应为 HH:MM，got: {time_str}")

        return sorted(list(unique_times))

    def get_briefing_times_as_time_objects(self) -> List[time]:
        """将简报时间字符串转换为time对象列表"""
        return [time.fromisoformat(t) for t in self.briefing_times]


class NotifierConfig(BaseModel):
    """通知配置"""

    model_config = ConfigDict(str_strip_whitespace=True)

    feishu_webhook_url: Optional[str] = Field(default=None, description="飞书机器人Webhook URL")
    feishu_signing_secret: Optional[str] = Field(default=None, description="飞书机器人签名密钥")

    @field_validator("feishu_webhook_url")
    @classmethod
    def validate_feishu_webhook_url(cls, v: Optional[str]) -> Optional[str]:
        if v is not None and not v.startswith(("https://open.feishu.cn/", "https://hooks.slack.com/")):
            raise ValueError("Webhook URL 必须是有效的飞书或Slack URL")
        return v


class CostConfig(BaseModel):
    """成本配置"""

    model_config = ConfigDict(str_strip_whitespace=True)

    costs: Dict[str, Dict[str, float]] = Field(default_factory=dict, description="不同模型的成本配置")

    @field_validator("costs")
    @classmethod
    def validate_costs(cls, v: Dict[str, Dict[str, float]]) -> Dict[str, Dict[str, float]]:
        for model_name, cost_dict in v.items():
            if not isinstance(cost_dict, dict):
                raise ValueError(f"模型 {model_name} 的成本配置必须是字典")

            for cost_type, cost_value in cost_dict.items():
                if not isinstance(cost_value, (int, float)) or cost_value < 0:
                    raise ValueError(f"模型 {model_name} 的 {cost_type} 成本必须是非负数")
        return v

    def get_model_cost(self, model_name: str, cost_type: str) -> Optional[float]:
        """获取指定模型的特定类型成本"""
        return self.costs.get(model_name, {}).get(cost_type)

    def set_model_cost(self, model_name: str, cost_type: str, cost_value: float) -> None:
        """设置指定模型的特定类型成本"""
        if model_name not in self.costs:
            self.costs[model_name] = {}
        self.costs[model_name][cost_type] = cost_value


class AppConfig(BaseModel):
    """应用程序主配置"""

    model_config = ConfigDict(
        str_strip_whitespace=True,
        validate_assignment=True,
        extra="forbid",  # 禁止额外字段
    )

    rss_feeds: List[str] = Field(..., min_length=1, description="RSS订阅源列表")
    filter_keywords: Optional[List[str]] = Field(default_factory=list, description="过滤关键词列表")
    text_model: LLMConfig = Field(..., description="文本模型配置")
    tavily_api_key: str = Field(..., min_length=1, description="Tavily API密钥")
    embedding_model: EmbeddingConfig = Field(..., description="嵌入模型配置")
    database: DatabaseConfig = Field(default_factory=DatabaseConfig, description="数据库配置")
    lancedb: LancedbConfig = Field(default_factory=LancedbConfig, description="LanceDB配置")
    deduplication_db: Dict[str, Any] = Field(
        default_factory=lambda: {"path": "./data/dedup.db", "retention_days": 7}, description="去重数据库配置"
    )
    scheduler: SchedulerConfig = Field(default_factory=SchedulerConfig, description="定时任务配置")
    notifier: NotifierConfig = Field(default_factory=NotifierConfig, description="通知配置")
    costs: Optional[CostConfig] = Field(default=None, description="成本配置")

    @field_validator("filter_keywords")
    @classmethod
    def handle_none_filter_keywords(cls, v: Optional[List[str]]) -> List[str]:
        """处理filter_keywords为None的情况"""
        if v is None:
            return []
        return v

    @field_validator("tavily_api_key")
    @classmethod
    def validate_tavily_key(cls, v: str) -> str:
        if v == "YOUR_TAVILY_API_KEY":
            raise ValueError("请替换真实的Tavily API密钥")
        return v

    @field_validator("rss_feeds")
    @classmethod
    def validate_rss_feeds(cls, v: List[str]) -> List[str]:
        if not v:
            raise ValueError("至少需要配置一个RSS订阅源")

        invalid_feeds = [feed for feed in v if not feed.startswith(("http://", "https://"))]
        if invalid_feeds:
            raise ValueError(f"无效的RSS URL: {invalid_feeds}")

        # 去重
        unique_feeds = list(set(v))
        if len(unique_feeds) != len(v):
            raise ValueError("RSS订阅源不能重复")

        return unique_feeds

    @field_validator("deduplication_db")
    @classmethod
    def validate_deduplication_db(cls, v: Dict[str, Any]) -> Dict[str, Any]:
        if "path" not in v:
            raise ValueError("去重数据库配置必须包含path字段")

        if "retention_days" in v:
            retention_days = v["retention_days"]
            if not isinstance(retention_days, int) or retention_days < 1:
                raise ValueError("retention_days必须是大于0的整数")

        return v

    def get_rss_feeds_count(self) -> int:
        """获取RSS订阅源数量"""
        return len(self.rss_feeds)

    def get_filtered_keywords_count(self) -> int:
        """获取过滤关键词数量"""
        return len(self.filter_keywords)

    def has_notifier_config(self) -> bool:
        """检查是否配置了通知"""
        return bool(self.notifier.feishu_webhook_url)

    def get_briefing_schedule_count(self) -> int:
        """获取简报调度次数"""
        return len(self.scheduler.briefing_times)
