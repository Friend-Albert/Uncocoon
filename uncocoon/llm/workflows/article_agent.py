# /Users/carpediem/project/Uncocoon/uncocoon/llm/workflows/article_agent.py
import json
import os
from typing import Any, Dict, Optional, Tuple

from langchain_core.prompts import ChatPromptTemplate
from langchain_core.runnables import Runnable

from uncocoon.exceptions import LLMConnectionError
from uncocoon.llm.langchain_client import LangChainLLMClient
from uncocoon.llm.workflows.content_fetcher import ContentFetcher
from uncocoon.logger_config import logger


class ArticleAgent:
    """
    负责单篇文章的两阶段判定与摘要，使用 LangChain 客户端执行对话。
    """

    def __init__(self, llm_client: LangChainLLMClient, content_fetcher: ContentFetcher):
        self.llm_client = llm_client
        self.content_fetcher = content_fetcher
        self.system_prompt_stage1 = self._load_prompt("system_prompt_stage1.txt")
        self.system_prompt_stage2 = self._load_prompt("system_prompt_stage2.txt")
        self.stage1_chain = self._build_stage1_chain()
        self.stage2_chain = self._build_stage2_chain()

    def _load_prompt(self, file_name: str) -> str:
        prompts_dir = os.path.join(os.path.dirname(__file__), "../..", "prompts")
        prompt_path = os.path.join(prompts_dir, file_name)
        try:
            with open(prompt_path, "r", encoding="utf-8") as f:
                return f.read()
        except FileNotFoundError as e:
            raise FileNotFoundError(f"Prompt file not found at path: {prompt_path}") from e

    def _extract_usage(self, message: Any) -> Dict[str, int]:
        """兼容 LangChain AIMessage 的 usage 元数据。"""
        metadata = getattr(message, "response_metadata", {}) or {}
        token_usage = metadata.get("token_usage") or metadata.get("usage") or {}
        return {
            "prompt_tokens": token_usage.get("prompt_tokens", token_usage.get("input_tokens", 0)) or 0,
            "completion_tokens": token_usage.get("completion_tokens", token_usage.get("output_tokens", 0)) or 0,
        }

    def _build_stage1_chain(self) -> Runnable:
        """阶段一链路：prompt -> 模型（JSON输出）。"""
        prompt = ChatPromptTemplate.from_messages(
            [
                ("system", self.system_prompt_stage1),
                ("user", "<article>\n<title>{title}</title>\n<summary>{summary}</summary>\n</article>"),
            ]
        )
        model = self.llm_client.chat.bind(
            response_format={"type": "json_object"},
            extra_body={"thinking": {"type": "disabled"}},
            temperature=0.0,
        )
        return prompt | model

    def _build_stage2_chain(self) -> Runnable:
        """阶段二链路：prompt -> 模型（JSON输出）。"""
        prompt = ChatPromptTemplate.from_messages(
            [
                ("system", self.system_prompt_stage2),
                (
                    "user",
                    "<article>\n"
                    "<importance>{importance}</importance>\n"
                    "<title>{title}</title>\n"
                    "<summary>{summary}</summary>\n"
                    "<content>{content}</content>\n"
                    "</article>",
                ),
            ]
        )
        model = self.llm_client.chat.bind(
            response_format={"type": "json_object"},
            temperature=0.5,
        )
        return prompt | model

    def process_article(
        self, article: Dict[str, Any]
    ) -> Tuple[Optional[Dict[str, Any]], Optional[Dict[str, int]], Optional[str], str]:
        """
        处理单篇新闻文章，执行两阶段分析。
        """
        usage = {"prompt_tokens": 0, "completion_tokens": 0}
        full_content = None
        importance_string = "ignore"
        result_stage1: Optional[Dict[str, Any]] = None
        importance = None

        # 阶段 1：快速评估
        try:
            summary_for_stage1 = (
                article["summary"] if len(article["summary"]) > 100 else article.get("content", article["summary"])
            )
            response_stage1 = self.stage1_chain.invoke({"title": article["title"], "summary": summary_for_stage1})
            usage1 = self._extract_usage(response_stage1)
            usage = usage1
            result_stage1 = json.loads(response_stage1.content)
            importance = result_stage1.get("importance")

            if importance == "不重要":
                logger.debug("%s-不重要-%s", article.get("title"), usage1)
                return None, usage, None, "ignore"

            if importance == "低":
                full_content = self.content_fetcher.fetch_article_content(article["link"], summary=article["summary"])
                return result_stage1, usage, full_content, "low"

        except Exception as e:
            logger.error("处理文章时出错 (阶段 1): %s", e, exc_info=True)
            raise LLMConnectionError(f"LLM API 调用在阶段 1 失败: {e}")

        # 阶段 2：深度摘要
        try:
            full_content = self.content_fetcher.fetch_article_content(article["link"], summary=article["summary"])
            if not full_content:
                logger.info("正文为空，使用摘要作为阶段二输入: %s", article.get("title"))
                try:
                    from uncocoon.metrics import metrics

                    metrics.record_degradation("article.summary_fallback")
                except Exception:
                    pass
            content_for_stage2 = full_content if full_content else article["summary"]
            response_stage2 = self.stage2_chain.invoke(
                {
                    "importance": importance,
                    "title": article["title"],
                    "summary": article["summary"],
                    "content": content_for_stage2,
                }
            )
            usage2 = self._extract_usage(response_stage2)
            usage["prompt_tokens"] += usage2["prompt_tokens"]
            usage["completion_tokens"] += usage2["completion_tokens"]

            final_result = json.loads(response_stage2.content)
            final_importance = final_result.get("importance", "中").lower()
            importance_string = "high" if final_importance == "高" else "medium"

            return final_result, usage, full_content, importance_string

        except Exception as e:
            logger.error("处理文章时出错 (阶段 2): %s", e, exc_info=True)
            fallback_importance = (importance or "中").lower()
            return result_stage1, usage, full_content, fallback_importance
