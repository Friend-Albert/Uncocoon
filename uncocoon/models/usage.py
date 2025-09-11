"""
定义用于追踪 LLM 调用消耗的 token 数量的数据模型。
"""

from pydantic import BaseModel, Field


class TotalUsage(BaseModel):
    """
    一个用于累计 LLM 调用过程中的 token 使用量的数据模型。
    """

    prompt_tokens: int = Field(default=0, description="输入提示的 token 数量")
    completion_tokens: int = Field(default=0, description="模型生成内容的 token 数量")
