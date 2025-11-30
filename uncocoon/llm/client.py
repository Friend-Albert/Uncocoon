import time
from typing import Any, Dict, List, Optional

import openai

from uncocoon.config import get_config_manager
from uncocoon.logger_config import logger
from uncocoon.metrics import metrics


class LLMConnectionError(Exception):
    """连接或使用 LLM API 失败的自定义异常。"""

    pass


class CoreLLMClient:
    """
    封装底层的 LLM API 客户端，提供通用的聊天补全和 embedding 服务。
    """

    def __init__(self):
        config_manager = get_config_manager()
        text_model_config = config_manager.get("text_model", {})
        self.api_key = text_model_config.get("api_key")
        self.model_name = text_model_config.get("model_name")
        self.base_url = text_model_config.get("base_url")

        if not self.api_key or not self.base_url or not self.model_name:
            raise LLMConnectionError("文本模型配置不完整 (api_key, base_url, model_name)。")

        self.client = openai.OpenAI(api_key=self.api_key, base_url=self.base_url)
        logger.info(f"CoreLLMClient 初始化完成，模型: {self.model_name}")

    def chat_completion(
        self,
        messages: List[Dict[str, str]],
        model: Optional[str] = None,
        response_format: Optional[Dict[str, str]] = None,
        temperature: Optional[float] = None,
        timeout: Optional[int] = None,
        extra_body: Optional[Dict[str, Any]] = None,
        tools: Optional[List[Dict[str, Any]]] = None,  # 新增 tools 参数
        tool_choice: Optional[str] = None,  # 新增 tool_choice 参数
    ) -> Any:
        """
        执行聊天补全请求。
        """
        start_ts = time.perf_counter()
        success = False
        try:
            response = self.client.chat.completions.create(
                model=model if model else self.model_name,
                messages=messages,
                response_format=response_format,
                temperature=temperature,
                timeout=timeout,
                extra_body=extra_body,
                tools=tools,  # 传递 tools 参数
                tool_choice=tool_choice,  # 传递 tool_choice 参数
            )
            success = True
            return response
        except Exception as e:
            logger.error(f"LLM chat completion 失败: {e}", exc_info=True)
            raise LLMConnectionError(f"LLM chat completion 失败: {e}")
        finally:
            duration_ms = (time.perf_counter() - start_ts) * 1000
            metrics.record_llm_call("chat", duration_ms, success)

    def embedding_completion(self, texts: List[str]) -> Optional[List[List[float]]]:
        """
        为给定文本列表生成 embedding 向量列表。
        """
        start_ts = time.perf_counter()
        success = False
        try:
            embedding_config = get_config_manager().get("embedding_model", {})
            model_name = embedding_config.get("model_name")
            if not model_name:
                raise LLMConnectionError("Embedding 模型名称未在配置中找到。")

            response = self.client.embeddings.create(input=texts, model=model_name)
            success = True
            return [d.embedding for d in response.data]
        except Exception as e:
            logger.error(f"生成 embedding 时出错: {e}", exc_info=True)
            raise LLMConnectionError(f"生成 embedding 时出错: {e}")
        finally:
            duration_ms = (time.perf_counter() - start_ts) * 1000
            metrics.record_llm_call("embedding", duration_ms, success)
