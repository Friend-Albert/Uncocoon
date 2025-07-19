# /Users/carpediem/project/SmartBrief/llm_processor.py

import openai
import json
import requests
from bs4 import BeautifulSoup
from newspaper import Article, Config
from typing import List, Dict, Any, Optional, Tuple
import os

# Import the shared logger
from smartbrief.logger_config import logger
from smartbrief.config import config_manager

# Custom Exception for LLM related errors
class LLMConnectionError(Exception):
    """Custom exception for failures in connecting to or using the LLM API."""
    pass

class LLMProcessor:
    """
    负责所有与大语言模型 (LLM) 的交互，以处理和分析新闻文章。
    """

    def __init__(self):
        """
        初始化 LLMProcessor 实例。
        """
        # Configure newspaper
        self.newspaper_config = Config()
        self.newspaper_config.request_timeout = 10
        self.newspaper_config.browser_user_agent = 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36'

        # stats
        self.total_usage = {"prompt_tokens": 0, "completion_tokens": 0}
        self.article = {'ignore':0, 'low':0, 'med':0, 'high':0}
        
        # Load prompts
        self.system_prompt_stage1 = self._load_prompt("system_prompt_stage1.txt")
        self.system_prompt_stage2 = self._load_prompt("system_prompt_stage2.txt")
        self.system_prompt_briefing = self._load_prompt("system_prompt_briefing.txt")

    def _load_prompt(self, file_name: str) -> str:
        """Loads a prompt from the prompts directory."""
        prompt_path = os.path.join(os.path.dirname(__file__), "prompts", file_name)
        with open(prompt_path, "r", encoding="utf-8") as f:
            return f.read()

    def _fetch_article_content(self, url: str, max_length: int = 2000) -> str:
        """
        从 URL 智能提取文章正文内容。

        Args:
            url (str): 文章的 URL。
            max_length (int): 返回内容的最大长度。

        Returns:
            str: 提取的文章文本内容，如果失败则返回空字符串。
        """
        try:
            # 使用 newspaper3k 提取正文, 指定语言为中文
            article = Article(url, config=self.newspaper_config, language='zh')
            article.download()
            article.parse()
            return article.text[:max_length]
        except Exception as e:
            logger.warning(f"使用 newspaper3k 提取文章正文失败 (URL: {url}): {e}")
            return ""

    def process_single_article(self, article: Dict[str, Any]) -> Tuple[Optional[Dict[str, Any]], Optional[Dict[str, int]]]:
        """
        处理单篇新闻文章，执行两阶段分析：重要性评估和深度摘要。

        Args:
            article (Dict[str, Any]): 包含 'title', 'link', 和 'content' (摘要) 的文章字典。

        Returns:
            一个元组 (result, usage_data)。如果文章被过滤或处理失败，result 为 None。
        """
        openai_config = config_manager.get("openai", {})
        api_key = openai_config.get("api_key")
        model = openai_config.get("model", "gpt-3.5-turbo")

        if not api_key or api_key == "YOUR_OPENAI_API_KEY":
            raise LLMConnectionError("OpenAI API key 未配置或无效。")

        client = openai.OpenAI(
            api_key=api_key,
            base_url=openai_config.get("base_url")
        )
        # --- 阶段 1: 快速重要性评估 ---
        try:
            if len(article['summary']) < 100 and len(article['content']) < 1000:
                summary = article['content']
            else:
                summary = article['summary']
            user_prompt_stage1 = f"""<article>
                <title>{article['title']}</title>
                <summary>{summary}</summary>
                </article>"""
            
            response_stage1 = client.chat.completions.create(
                model=model,
                messages=[
                    {"role": "system", "content": self.system_prompt_stage1},
                    {"role": "user", "content": user_prompt_stage1}
                ],
                response_format={"type": "json_object"},
                extra_body={"thinking": {"type": "disabled"}},
                temperature=0.0
            )
            usage1 = response_stage1.usage
            self.total_usage["prompt_tokens"] += usage1.prompt_tokens
            self.total_usage["completion_tokens"] += usage1.completion_tokens
            usage = {"prompt_tokens": usage1.prompt_tokens, "completion_tokens": usage1.completion_tokens}
            
            result_stage1 = json.loads(response_stage1.choices[0].message.content)
            importance = result_stage1.get("importance")

            if importance == "不重要":
                logger.info(f"{article['title']}-不重要-{usage1.total_tokens} tokens")
                self.article['ignore'] += 1
                return None, usage
            elif importance == "低":
                self.article['low'] += 1
                return result_stage1, usage

        except Exception as e:
            logger.error(f"处理文章时出错 (阶段 1): {e}")
            raise LLMConnectionError(f"LLM API call failed during stage 1: {e}")

        # --- 阶段 2: 深度分析与摘要 ---
        try:
            # 从新闻原链接获取内容
            content = self._fetch_article_content(article['link'])
            if not content:
                logger.warning(f"无法从链接获取内容，将使用原文摘要进行分析: {article['link']}")
                content = article['summary']

            user_prompt_stage2 = f"""<article>
                <importance>{importance}</importance>
                <title>{article['title']}</title>
                <summary>{article['summary']}</summary>
                <content>
                {content}
                </content>
                </article>"""

            response_stage2 = client.chat.completions.create(
                model=model,
                messages=[
                    {"role": "system", "content": self.system_prompt_stage2},
                    {"role": "user", "content": user_prompt_stage2}
                ],
                response_format={"type": "json_object"},
                extra_body={"thinking": {"type": "disabled"}},
                temperature=0.5
            )
            usage2 = response_stage2.usage
            self.total_usage["prompt_tokens"] += usage2.prompt_tokens
            self.total_usage["completion_tokens"] += usage2.completion_tokens
            usage["prompt_tokens"] += usage2.prompt_tokens
            usage["completion_tokens"] += usage2.completion_tokens
            
            final_result = json.loads(response_stage2.choices[0].message.content)
            importance = final_result.get("importance")
            if importance == "中":
                self.article['med'] += 1
            elif importance == "高":
                self.article['high'] += 1
            
            return final_result, usage

        except Exception as e:
            logger.error(f"处理文章时出错 (阶段 2): {e}")
            return None

    def generate_briefing_analysis(self, articles: List[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
        """
        对一个周期内的重要新闻进行宏观总结和未来展望。

        Args:
            articles (List[Dict[str, Any]]): 一个包含重要性为“高”和“中”的新闻的列表。

        Returns:
            一个元组 (analysis, usage_data)，如果失败则都为 None。
        """
        openai_config = config_manager.get("openai", {})
        api_key = openai_config.get("api_key")
        model = openai_config.get("model", "gpt-3.5-turbo")

        if not api_key or api_key == "YOUR_OPENAI_API_KEY":
            logger.error("OpenAI API key 未配置或无效。")
            return None

        client = openai.OpenAI(
            api_key=api_key,
            base_url=openai_config.get("base_url")
        )

        # 将文章信息格式化为简洁的列表
        article_summaries = "\n".join([
            f"- {a['title']}: {a['summary']}" for a in articles
        ])
        user_prompt = f"请根据以下重点新闻列表生成一份市场分析报告：\n\n{article_summaries}"

        try:
            response = client.chat.completions.create(
                model=model,
                messages=[
                    {"role": "system", "content": self.system_prompt_briefing},
                    {"role": "user", "content": user_prompt}
                ],
                response_format={"type": "json_object"},
                temperature=0.7
            )

            analysis = json.loads(response.choices[0].message.content)
            usage = response.usage
            self.total_usage["prompt_tokens"] += usage.prompt_tokens
            self.total_usage["completion_tokens"] += usage.completion_tokens
            
            logger.info("简报宏观分析已生成。")
            return analysis

        except Exception as e:
            logger.error(f"生成简报分析时出错: {e}")
            return None
    
    def get_stat(self):
        return self.total_usage, self.article
    
    def reset_stat(self):
        self.total_usage = {"prompt_tokens": 0, "completion_tokens": 0}
        self.article = {'ignore':0, 'low':0, 'med':0, 'high':0}
