"""
定义所有 Agent 的核心抽象基类。
"""

import abc
from typing import Any, AsyncIterable, Callable, List

from openai.types.chat import ChatCompletionChunk
from pydantic import BaseModel, Field

from uncocoon.models.events import BaseEvent
from uncocoon.models.usage import TotalUsage
from uncocoon.state.global_state import GlobalState


class Agent(abc.ABC, BaseModel):
    """
    所有可运行 Agent 的核心抽象基类 (Interface)。

    定义了一个 Agent 的基本属性和必须实现的核心方法 `astream`。
    它使用 Pydantic 进行数据校验，并声明为抽象基类 (`abc.ABC`)，
    这意味着它不能被直接实例化，必须被继承。
    """

    name: str = Field(default="", description="Agent 的名称")
    instruction: str = Field(default="", description="对 Agent 的核心指令或系统提示")
    llm_model: str = Field(default="", description="Agent 执行时使用的 LLM 模型名称")
    tools: List[Callable] = Field(default_factory=list, description="Agent 可使用的工具列表")

    class Config:
        """Pydantic模型的配置类。"""

        arbitrary_types_allowed = True

    @abc.abstractmethod
    async def astream(
        self,
        global_state: GlobalState,
        **kwargs,
    ) -> AsyncIterable[BaseEvent]:
        """
        以异步流的方式运行 Agent 的核心方法。

        这是一个必须被子类实现的抽象方法。
        它接收一个全局状态对象，并以异步生成器的方式，
        流式地返回一系列事件（BaseEvent的子类）。

        Args:
            global_state: 贯穿整个执行过程的全局状态对象。
            **kwargs: 其他特定于子类实现的参数。

        Yields:
            BaseEvent 的实例，代表执行过程中的各种事件。
        """
        # https://github.com/python/mypy/issues/5142
        # mypy 目前对于异步生成器的类型检查支持不完善，这行代码是为了类型兼容性。
        if False:
            yield

    @classmethod
    def record_usage(cls, chunk: Any, total_usage: TotalUsage) -> None:
        """
        一个工具方法，用于从 LLM API 返回的流式块中解析和记录 token 使用量。

        Args:
            chunk: 从 LLM API 流式返回的任意一个数据块。
            total_usage: 用于累计 token 数量的 TotalUsage 对象。
        """
        if not isinstance(chunk, ChatCompletionChunk):
            return
        if chunk.usage:
            total_usage.prompt_tokens += chunk.usage.prompt_tokens
            total_usage.completion_tokens += chunk.usage.completion_tokens
