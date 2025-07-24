# /Users/carpediem/project/Uncocoon/smartbrief/llm_processor.py

import json
import os
from typing import Any, Dict, List, Optional, Tuple

import openai
from newspaper import Article, Config

from uncocoon.config import get_config_manager

# 导入共享的 logger
from uncocoon.logger_config import logger


# LLM 相关错误的自定义异常
class LLMConnectionError(Exception):
    """连接或使用 LLM API 失败的自定义异常。"""

    pass


class LLMProcessor:
    """
    负责所有与大语言模型 (LLM) 的交互，以处理和分析新闻文章。
    """

    def __init__(self):
        """
        初始化 LLMProcessor 实例。
        """
        # 配置 newspaper
        self.newspaper_config = Config()
        self.newspaper_config.request_timeout = 10
        self.newspaper_config.browser_user_agent = (
            "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/126.0.0.0 Safari/537.36"
        )
        self.newspaper_config.memoize_articles = False
        self.newspaper_config.fetch_images = False

        # 统计信息
        self.total_usage = {"prompt_tokens": 0, "completion_tokens": 0}
        self.article_stats = {"ignore": 0, "low": 0, "medium": 0, "high": 0}

        # 加载提示
        self.system_prompt_stage1 = self._load_prompt("system_prompt_stage1.txt")
        self.system_prompt_stage2 = self._load_prompt("system_prompt_stage2.txt")
        self.system_prompt_briefing = self._load_prompt("system_prompt_briefing.txt")

        # 设置文本模型客户端
        config_manager = get_config_manager()
        text_model_config = config_manager.get("text_model", {})
        self.api_key = text_model_config.get("api_key")
        self.model_name = text_model_config.get("model_name")
        self.base_url = text_model_config.get("base_url")

        if not self.api_key or not self.base_url or not self.model_name:
            raise LLMConnectionError(
                "文本模型配置不完整 (api_key, base_url, model_name)。"
            )

        self.client = openai.OpenAI(api_key=self.api_key, base_url=self.base_url)

    def _load_prompt(self, file_name: str) -> str:
        """从 prompts 目录加载提示。"""
        prompt_path = os.path.join(os.path.dirname(__file__), "prompts", file_name)
        with open(prompt_path, "r", encoding="utf-8") as f:
            return f.read()

    def _fetch_article_content(self, url: str, max_length: int = 4000) -> str:
        """
        从 URL 智能提取文章正文内容。
        """
        try:
            article = Article(url, config=self.newspaper_config, language="zh")
            article.download()
            article.parse()
            return article.text[:max_length]
        except Exception as e:
            logger.warning(f"使用 newspaper3k 提取文章正文失败 (URL: {url}): {e}")
            return ""

    def process_single_article(
        self, article: Dict[str, Any]
    ) -> Tuple[Optional[Dict[str, Any]], Optional[Dict[str, int]], Optional[str]]:
        """
        处理单篇新闻文章，执行两阶段分析，并返回原文内容。
        """
        usage = {"prompt_tokens": 0, "completion_tokens": 0}
        full_content = None

        # --- 阶段 1: 快速重要性评估 ---
        try:
            summary_for_stage1 = (
                article["summary"]
                if len(article["summary"]) > 100
                else article.get("content", article["summary"])
            )
            user_prompt_stage1 = (
                f"""<article>\n<title>{article["title"]}</title>\n"""
                f"""<summary>{summary_for_stage1}</summary>\n</article>"""
            )

            response_stage1 = self.client.chat.completions.create(
                model=self.model_name,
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
            self.total_usage["prompt_tokens"] += usage1.prompt_tokens
            self.total_usage["completion_tokens"] += usage1.completion_tokens

            result_stage1 = json.loads(response_stage1.choices[0].message.content)
            importance = result_stage1.get("importance")

            if importance == "不重要":
                logger.info(f"{article['title']}-不重要-{usage1.total_tokens} tokens")
                self.article_stats["ignore"] += 1
                return None, usage, None

            if importance == "低":
                self.article_stats["low"] += 1
                full_content = self._fetch_article_content(article["link"])
                return result_stage1, usage, full_content  # 直接返回，不进入第二阶段

        except Exception as e:
            logger.error(f"处理文章时出错 (阶段 1): {e}")
            raise LLMConnectionError(f"LLM API 调用在阶段 1 失败: {e}")

        # --- 阶段 2: 深度分析与摘要 (仅限 高/中 重要性) ---
        try:
            full_content = self._fetch_article_content(article["link"])
            content_for_stage2 = full_content if full_content else article["summary"]

            user_prompt_stage2 = (
                f"""<article>\n<importance>{importance}</importance>\n"""
                f"""<title>{article["title"]}</title>\n"""
                f"""<summary>{article["summary"]}</summary>\n"""
                f"""<content>{content_for_stage2}</content>\n</article>"""
            )

            response_stage2 = self.client.chat.completions.create(
                model=self.model_name,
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
            self.total_usage["prompt_tokens"] += usage2.prompt_tokens
            self.total_usage["completion_tokens"] += usage2.completion_tokens

            final_result = json.loads(response_stage2.choices[0].message.content)
            final_importance = final_result.get("importance", "中").lower()  # 默认是中

            if final_importance == "高":
                self.article_stats["high"] += 1
            elif final_importance == "中":
                self.article_stats["medium"] += 1

            return final_result, usage, full_content

        except Exception as e:
            logger.error(f"处理文章时出错 (阶段 2): {e}")
            # 回退：如果第二阶段失败，使用第一阶段的结果，但标记为它原有的等级（高或中）
            original_importance = importance.lower()
            if original_importance in self.article_stats:
                self.article_stats[original_importance] += 1
            return result_stage1, usage, full_content

    def get_embedding(self, text: str) -> Optional[List[float]]:
        """
        为给定文本生成 embedding 向量。
        """
        try:
            embedding_config = get_config_manager().get("embedding_model", {})
            model_name = embedding_config.get("model_name")
            if not model_name:
                raise LLMConnectionError("Embedding 模型名称未在配置中找到。")

            response = self.client.embeddings.create(input=[text], model=model_name)
            return response.data[0].embedding
        except Exception as e:
            logger.error(f"生成 embedding 时出错: {e}")
            return None

    def generate_briefing_analysis(
        self, articles: List[Dict[str, Any]]
    ) -> Optional[Dict[str, Any]]:
        """
        对一个周期内的重要新闻进行宏观总结和未来展望。
        """
        article_summaries = "\n".join(
            [f"- {a['title']}: {a['summary']}" for a in articles]
        )
        user_prompt = (
            f"请根据以下重点新闻列表生成一份市场分析报告：\n\n{article_summaries}"
        )

        raw_content = ""  # 初始化为空字符串，确保在异常情况下也能被引用
        try:
            response = self.client.chat.completions.create(
                model=self.model_name,
                messages=[
                    {"role": "system", "content": self.system_prompt_briefing},
                    {"role": "user", "content": user_prompt},
                ],
                response_format={"type": "json_object"},
                temperature=0.7,
            )
            raw_content = response.choices[0].message.content
            analysis = json.loads(raw_content)
            usage = response.usage
            self.total_usage["prompt_tokens"] += usage.prompt_tokens
            self.total_usage["completion_tokens"] += usage.completion_tokens
            logger.info("简报宏观分析已生成。")
            return analysis
        except json.JSONDecodeError as e:
            logger.error(f"生成简报分析时JSON解析失败: {e}")
            logger.error(f"LLM返回的原始数据 (无法解析): {raw_content}")
            return None
        except Exception as e:
            logger.error(f"生成简报分析时出现未知错误: {e}")
            return None

    def get_stat(self):
        return self.total_usage, self.article_stats

    def reset_stat(self):
        self.total_usage = {"prompt_tokens": 0, "completion_tokens": 0}
        self.article_stats = {"ignore": 0, "low": 0, "medium": 0, "high": 0}
