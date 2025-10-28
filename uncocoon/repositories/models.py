"""领域模型定义

该模块定义了系统的核心业务实体，使用dataclass提供类型安全的数据结构。
这些模型替代了传统的字典传递，提供更好的IDE支持和类型检查。
"""

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Optional


class Importance(Enum):
    """文章重要性枚举"""

    HIGH = "高"
    MEDIUM = "中"
    LOW = "低"
    IGNORE = "不重要"

    @classmethod
    def from_string(cls, value: str) -> "Importance":
        """从字符串创建Importance枚举值"""
        mapping = {
            "高": cls.HIGH,
            "中": cls.MEDIUM,
            "低": cls.LOW,
            "不重要": cls.IGNORE,
        }
        return mapping.get(value, cls.LOW)


@dataclass
class Article:
    """文章领域模型"""

    # 基本信息
    id: Optional[int] = None
    title: str = ""
    link: str = ""
    content: str = ""

    # 处理结果
    summary: str = ""
    importance: Importance = Importance.LOW
    entities: List[str] = field(default_factory=list)

    # 时间信息
    published_time: Optional[datetime] = None
    created_at: Optional[datetime] = None

    # 状态标记
    is_sent_briefing: bool = False
    is_sent_report: bool = False

    # 统计信息
    prompt_tokens: int = 0
    completion_tokens: int = 0

    @property
    def total_tokens(self) -> int:
        """获取总token数"""
        return self.prompt_tokens + self.completion_tokens

    def to_dict(self) -> Dict[str, Any]:
        """转换为字典格式（向后兼容）"""
        return {
            "id": self.id,
            "title": self.title,
            "link": self.link,
            "content": self.content,
            "summary": self.summary,
            "importance": self.importance.value,
            "entities": self.entities,
            "published_time": self.published_time,
            "created_at": self.created_at,
            "is_sent_briefing": self.is_sent_briefing,
            "is_sent_report": self.is_sent_report,
            "prompt_tokens": self.prompt_tokens,
            "completion_tokens": self.completion_tokens,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Article":
        """从字典创建Article对象（向后兼容）"""
        return cls(
            id=data.get("id"),
            title=data.get("title", ""),
            link=data.get("link", ""),
            content=data.get("content", ""),
            summary=data.get("summary", ""),
            importance=Importance.from_string(data.get("importance", "低")),
            entities=data.get("entities", []),
            published_time=data.get("published_time"),
            created_at=data.get("created_at"),
            is_sent_briefing=data.get("is_sent_briefing", data.get("is_sent_in_briefing", False)),
            is_sent_report=data.get("is_sent_report", data.get("is_sent_as_alert", False)),
            prompt_tokens=data.get("prompt_tokens", 0),
            completion_tokens=data.get("completion_tokens", 0),
        )


@dataclass
class Trend:
    """趋势领域模型"""

    name: str
    score: float
    last_updated: datetime
    entity_count: int = 0

    # 可选的描述信息
    description: Optional[str] = None
    related_entities: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        """转换为字典格式"""
        return {
            "name": self.name,
            "score": self.score,
            "last_updated": self.last_updated.isoformat() if self.last_updated else None,
            "entity_count": self.entity_count,
            "description": self.description,
            "related_entities": self.related_entities,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Trend":
        """从字典创建Trend对象"""
        last_updated = data.get("last_updated")
        if isinstance(last_updated, str):
            last_updated = datetime.fromisoformat(last_updated)

        return cls(
            name=data["name"],
            score=float(data["score"]),
            last_updated=last_updated,
            entity_count=data.get("entity_count", 0),
            description=data.get("description"),
            related_entities=data.get("related_entities", []),
        )


@dataclass
class Briefing:
    """简报领域模型"""

    id: Optional[int] = None
    generation_date: Optional[datetime] = None
    content: str = ""

    # 统计信息
    importance_score: float = 0.0
    article_count: int = 0

    # Token使用情况
    token_usage: Dict[str, Any] = field(default_factory=dict)

    # 可选字段
    title: Optional[str] = None
    topic: Optional[str] = None

    @property
    def total_prompt_tokens(self) -> int:
        """获取输入token总数"""
        return self.token_usage.get("prompt_tokens", 0)

    @property
    def total_completion_tokens(self) -> int:
        """获取输出token总数"""
        return self.token_usage.get("completion_tokens", 0)

    @property
    def total_tokens(self) -> int:
        """获取总token数"""
        return self.total_prompt_tokens + self.total_completion_tokens

    def to_dict(self) -> Dict[str, Any]:
        """转换为字典格式"""
        return {
            "id": self.id,
            "generation_date": self.generation_date.isoformat() if self.generation_date else None,
            "content": self.content,
            "importance_score": self.importance_score,
            "article_count": self.article_count,
            "token_usage": self.token_usage,
            "title": self.title,
            "topic": self.topic,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Briefing":
        """从字典创建Briefing对象"""
        generation_date = data.get("generation_date")
        if isinstance(generation_date, str):
            generation_date = datetime.fromisoformat(generation_date)

        return cls(
            id=data.get("id"),
            generation_date=generation_date,
            content=data.get("content", ""),
            importance_score=float(data.get("importance_score", 0.0)),
            article_count=data.get("article_count", 0),
            token_usage=data.get("token_usage", {}),
            title=data.get("title"),
            topic=data.get("topic"),
        )
