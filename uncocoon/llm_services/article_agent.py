# /Users/carpediem/project/Uncocoon/uncocoon/llm_services/article_agent.py
import json
import os
from typing import Any, Dict, Optional, Tuple

from uncocoon.exceptions import LLMConnectionError
from uncocoon.llm_services.content_fetcher import ContentFetcher
from uncocoon.llm_services.core_llm_client import CoreLLMClient
from uncocoon.logger_config import logger


class ArticleAgent:
    """
    一个专门负责处理单篇新闻文章，执行两阶段分析的智能体。
    """

    def __init__(self, llm_client: CoreLLMClient, content_fetcher: ContentFetcher):
        """
        初始化 ArticleAgent。

        Args:
            llm_client (CoreLLMClient): 用于与 LLM API 通信的客户端实例。
            content_fetcher (ContentFetcher): 用于获取文章内容的Fetcher实例。
        """
        self.llm_client = llm_client
        self.content_fetcher = content_fetcher

        # ArticleAgent 自行加载其所需的提示
        self.system_prompt_stage1 = self._load_prompt("system_prompt_stage1.txt")
        self.system_prompt_stage2 = self._load_prompt("system_prompt_stage2.txt")

    def _load_prompt(self, file_name: str) -> str:
        """从 prompts 目录加载提示。"""
        prompts_dir = os.path.join(os.path.dirname(__file__), "..", "prompts")
        prompt_path = os.path.join(prompts_dir, file_name)
        try:
            with open(prompt_path, "r", encoding="utf-8") as f:
                return f.read()
        except FileNotFoundError as e:
            raise FileNotFoundError(f"Prompt file not found at path: {prompt_path}") from e

    def process_article(
        self, article: Dict[str, Any]
    ) -> Tuple[Optional[Dict[str, Any]], Optional[Dict[str, int]], Optional[str], str]:
        """
        处理单篇新闻文章，执行两阶段分析。
        """
        usage = {"prompt_tokens": 0, "completion_tokens": 0}
        full_content = None
        importance_string = "ignore"  # 默认重要性

        # --- 阶段 1: 快速重要性评估 ---
        try:
            summary_for_stage1 = (
                article["summary"] if len(article["summary"]) > 100 else article.get("content", article["summary"])
            )
            user_prompt_stage1 = (
                f"""<article>\n<title>{article["title"]}</title>\n"""
                f"""<summary>{summary_for_stage1}</summary>\n</article>"""
            )

            response_stage1 = self.llm_client.chat_completion(
                messages=[
                    {"role": "system", "content": self.system_prompt_stage1},
                    {"role": "user", "content": user_prompt_stage1},
                ],
                response_format={"type": "json_object"},
                extra_body={"thinking": {"type": "disabled"}},
                temperature=0.0,
            )
            usage1 = response_stage1.usage
            usage = {
                "prompt_tokens": usage1.prompt_tokens,
                "completion_tokens": usage1.completion_tokens,
            }

            result_stage1 = json.loads(response_stage1.choices[0].message.content)
            importance = result_stage1.get("importance")

            if importance == "不重要":
                logger.debug(f"{article['title']}-不重要-{usage1.total_tokens} tokens")
                return None, usage, None, "ignore"

            if importance == "低":
                full_content = self.content_fetcher.fetch_article_content(article["link"])
                return result_stage1, usage, full_content, "low"

        except Exception as e:
            logger.error(f"处理文章时出错 (阶段 1): {e}")
            raise LLMConnectionError(f"LLM API 调用在阶段 1 失败: {e}")

        # --- 阶段 2: 深度分析与摘要 (仅限 高/中 重要性) ---
        try:
            full_content = self.content_fetcher.fetch_article_content(article["link"])
            content_for_stage2 = full_content if full_content else article["summary"]

            user_prompt_stage2 = (
                f"""<article>\n<importance>{importance}</importance>\n"""
                f"""<title>{article["title"]}</title>\n"""
                f"""<summary>{article["summary"]}</summary>\n"""
                f"""<content>{content_for_stage2}</content>\n</article>"""
            )

            response_stage2 = self.llm_client.chat_completion(
                messages=[
                    {"role": "system", "content": self.system_prompt_stage2},
                    {"role": "user", "content": user_prompt_stage2},
                ],
                response_format={"type": "json_object"},
                temperature=0.5,
            )
            usage2 = response_stage2.usage
            usage["prompt_tokens"] += usage2.prompt_tokens
            usage["completion_tokens"] += usage2.completion_tokens

            final_result = json.loads(response_stage2.choices[0].message.content)
            final_importance = final_result.get("importance", "中").lower()

            if final_importance == "高":
                importance_string = "high"
            else:
                importance_string = "medium"

            return final_result, usage, full_content, importance_string

        except Exception as e:
            logger.error(f"处理文章时出错 (阶段 2): {e}")
            # 回退逻辑：如果第二阶段失败，使用第一阶段的结果
            original_importance = importance.lower()
            return result_stage1, usage, full_content, original_importance
