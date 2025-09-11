"""
定义 Agent 在运行过程中向外部发送的事件的数据模型。
"""

from typing import Any, Dict, List, Optional

from pydantic import BaseModel

from uncocoon.models.planning import Planning, PlanningItem
from uncocoon.models.usage import TotalUsage


class BaseEvent(BaseModel):
    """
    所有事件模型的基类，为所有事件提供一个通用的基础结构。
    """

    pass


class OutputTextEvent(BaseEvent):
    """代表模型正在流式输出最终答案的文本。"""

    delta: str


class ReasoningEvent(BaseEvent):
    """代表模型正在流式输出其思考过程的文本。"""

    delta: str


class AssignTodoEvent(BaseEvent):
    """代表 Supervisor 正在将一个任务分配给某个 Worker。"""

    agent_name: str
    planning_item: PlanningItem


class PlanningEvent(BaseEvent):
    """代表任务规划发生了变化（创建或更新）。"""

    action: str  # e.g., "made", "update", "denied"
    planning: Planning
    usage: Optional[TotalUsage] = None


class ErrorEvent(BaseEvent):
    """代表在执行过程中发生了错误。"""

    message: str
    api_exception: Optional[Any] = None  # Can be a more specific Exception type later


class KnowledgeBaseResultEvent(BaseEvent):
    """代表知识库专家的检索结果。"""

    documents: List[Dict[str, Any]]


class WebSearchResultEvent(BaseEvent):
    """代表网络搜索专家的搜索结果。"""

    documents: List[Dict[str, Any]]


class GapAnalysisResultEvent(BaseEvent):
    """代表思考专家（GapAnalysisWorker）的分析结果。"""

    gaps_json: str  # 直接传递LLM生成的原始JSON字符串
