import time
from typing import Any, Dict, List, Optional

from langchain_core.callbacks import BaseCallbackHandler
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage
from langchain_core.runnables import RunnableConfig
from langchain_openai import ChatOpenAI

from uncocoon.config import get_config_manager
from uncocoon.exceptions import LLMConnectionError
from uncocoon.llm.embeddings import BypassTokenEmbeddings
from uncocoon.logger_config import logger
from uncocoon.metrics import metrics


class _LLMObsCallback(BaseCallbackHandler):
    """记录 LangChain 调用的用量/耗时的轻量级回调。"""

    def on_llm_end(self, response, *, run_id, parent_run_id=None, **kwargs):  # noqa: D401
        # 兼容不同 LangChain 版本：可能是 LLMResult.llm_output 或 AIMessage.response_metadata
        meta = {}
        if hasattr(response, "response_metadata"):
            meta = response.response_metadata or {}
        elif hasattr(response, "llm_output"):
            meta = response.llm_output or {}
        usage = meta.get("token_usage", {})
        logger.debug(
            "[LC-OBS] run=%s prompt_tokens=%s completion_tokens=%s",
            run_id,
            usage.get("prompt_tokens", usage.get("input_tokens")),
            usage.get("completion_tokens", usage.get("output_tokens")),
        )


class LangChainLLMClient:
    """
    LangChain 版基础客户端，提供聊天和 embedding 能力。

    设计目标：
    - 复用现有配置（text_model / embedding_model）
    - 统一记录 metrics
    - 为后续 LCEL 链路提供底层支撑
    """

    def __init__(self):
        config = get_config_manager()

        text_model_config = config.get("text_model", {})
        self.chat_model_name = text_model_config.get("model_name")
        self.chat_api_key = text_model_config.get("api_key")
        self.chat_base_url = text_model_config.get("base_url")
        temperature = text_model_config.get("temperature", 0.0)
        timeout = text_model_config.get("timeout", None)
        max_retries = text_model_config.get("max_retries", 3)

        if not all([self.chat_model_name, self.chat_api_key, self.chat_base_url]):
            raise LLMConnectionError("文本模型配置不完整 (api_key, base_url, model_name)。")

        self.chat = ChatOpenAI(
            model=self.chat_model_name,
            api_key=self.chat_api_key,
            base_url=self.chat_base_url,
            temperature=temperature,
            timeout=timeout,
            max_retries=max_retries,
        )
        self.embedding = BypassTokenEmbeddings(config_manager=config)
        self.callbacks = [_LLMObsCallback()]

    def _convert_messages(self, messages: List[Dict[str, str]]):
        """将 dict 消息转换为 LangChain 消息对象。"""
        converted = []
        for msg in messages:
            role = msg.get("role")
            content = msg.get("content", "")
            if role == "system":
                converted.append(SystemMessage(content=content))
            elif role == "assistant":
                converted.append(AIMessage(content=content))
            else:
                converted.append(HumanMessage(content=content))
        return converted

    def chat_completion(
        self,
        messages: List[Dict[str, str]],
        response_format: Optional[Dict[str, Any]] = None,
        tools: Optional[List[Dict[str, Any]]] = None,
        tool_choice: Optional[str] = None,
        temperature: Optional[float] = None,
        timeout: Optional[int] = None,
        extra_body: Optional[Dict[str, Any]] = None,
    ):
        """
        执行聊天请求；透传 OpenAI 接口支持的额外参数。
        """
        lc_messages = self._convert_messages(messages)
        start_ts = time.perf_counter()
        success = False
        try:
            cfg = RunnableConfig(tags=["langchain", "chat"], timeout=timeout, callbacks=self.callbacks)
            invoke_kwargs: Dict[str, Any] = {
                "config": cfg,
                "response_format": response_format,
                "temperature": temperature,
                "extra_body": extra_body,
            }
            if tools:
                invoke_kwargs["tools"] = tools
            if tool_choice:
                invoke_kwargs["tool_choice"] = tool_choice

            result = self.chat.invoke(lc_messages, **invoke_kwargs)
            success = True
            return result
        except Exception as e:
            logger.error(f"LangChain chat completion 失败: {e}", exc_info=True)
            raise LLMConnectionError(f"LangChain chat completion 失败: {e}")
        finally:
            duration_ms = (time.perf_counter() - start_ts) * 1000
            metrics.record_llm_call("chat_langchain", duration_ms, success)

    def embedding_completion(self, texts: List[str]) -> List[List[float]]:
        """
        生成 embedding 向量列表。
        """
        start_ts = time.perf_counter()
        success = False
        try:
            vectors = self.embedding.embed_documents(texts)
            success = True
            return vectors
        except Exception as e:
            logger.error(f"LangChain embedding 失败: {e}", exc_info=True)
            raise LLMConnectionError(f"LangChain embedding 失败: {e}")
        finally:
            duration_ms = (time.perf_counter() - start_ts) * 1000
            metrics.record_llm_call("embedding_langchain", duration_ms, success)
