"""
定义用于深度搜索 Agent 的状态管理模型。
"""

import abc
from typing import Optional

from pydantic import BaseModel, Field

from uncocoon.models.planning import Planning
from uncocoon.models.usage import TotalUsage


class DeepSearchState(BaseModel):
    """
    封装了一次深度搜索任务的所有状态信息。
    """

    root_task: str
    planning: Optional[Planning] = None
    total_usage: TotalUsage = Field(default_factory=TotalUsage)
    shared_context: dict = Field(default_factory=dict)  # 新增：用于在各Agent间共享信息的“黑板”


class DeepSearchStateManager(abc.ABC, BaseModel):
    """
    状态管理器的抽象基类。

    负责将 DeepSearchState 持久化（例如，保存到数据库或文件系统）
    和从持久化存储中恢复状态。
    """

    class Config:
        """Pydantic模型的配置类。"""

        arbitrary_types_allowed = True

    @abc.abstractmethod
    async def dump(self, state: DeepSearchState) -> None:
        """将当前状态持久化保存。"""
        pass

    @abc.abstractmethod
    async def load(self, root_task: str) -> Optional[DeepSearchState]:
        """
        根据根任务加载一个之前保存的状态。
        如果找不到，则返回 None。
        """
        pass
