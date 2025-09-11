"""
定义用于在 Agent 执行流程中传递和管理全局状态的数据模型。
"""

from pydantic import BaseModel

from uncocoon.state.deep_search_state import DeepSearchState  # 新增导入


class GlobalState(BaseModel):
    """
    用于在 Agent 的执行流程中携带和管理全局状态。
    这是一个基础骨架，后续将根据具体需求填充字段，
    例如：用户ID、会话ID、累积的上下文、中间结果等。
    """

    custom_state: DeepSearchState  # 新增 custom_state 属性
