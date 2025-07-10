# /Users/carpediem/project/SmartBrief/llm_processor.py

import openai
import json
import requests
from bs4 import BeautifulSoup
from newspaper import Article, Config
from typing import List, Dict, Any, Optional, Tuple

# Import the shared logger
from smartbrief.logger_config import logger
from smartbrief.config import config_manager

# Custom Exception for LLM related errors
class LLMConnectionError(Exception):
    """Custom exception for failures in connecting to or using the LLM API."""
    pass

# --- Prompt Templates ---

SYSTEM_PROMPT_STAGE1 = """
你是一位专业的财经与科技领域分析师。你的唯一任务是根据新闻的标题和摘要(可能为空)，评估其对股市或国家政策的潜在影响大小。
重要性评估标准为:
高: 对股市或国家政策有重大影响的突发性新闻。(占总体<1%)
中: 对股市或国家政策有一定影响的普通新闻或突发性新闻。(占总体<10%)
低: 对股市或国家政策可能产生影响的普通新闻。(占总体<20%)
不重要: 与股市或是国家政策几乎无关联的普通新闻。(占总体>70%)

**输出要求:**
- 你必须返回一个单一、有效的JSON对象。
- 该对象必须包含三个键："summary", "entities", 和 "importance"。
- "importance" 的值必须是以下五个字符串之一："高", "中", "低", "不重要"。
- "summary"是对文章的精炼摘要。不超过50字.
- "entities"是一个包含文章中关键实体的字符串列表（例如：公司名称、技术术语、政策法规）。如果无相关实体，则返回空列表。最多包含五个关键实体.
"""

SYSTEM_PROMPT_STAGE2 = """
你是一位专业的新闻编辑。你的任务是仔细分析所提供的新闻内容，并生成一个结构化的JSON输出。你会得到文章的内容和预先评估的重要性等级。
重要性评估标准为:
高: 对股市或国家政策有重大影响的突发性新闻(占总体<1%)
中: 对股市或国家政策有一定影响的普通新闻或突发性新闻(占总体<10%)

**输出要求:**
- 你必须返回一个单一、有效的JSON对象。
- 该对象必须包含三个键："summary", "entities", 和 "importance"。
- "importance":的值必须是以下三个字符串之一："高", "中"。
- "summary"是对文章的不超过100字的精炼摘要。
- "entities"是一个包含文章中关键实体的字符串列表（例如：公司名称、技术术语、政策法规）。如果无相关实体，则返回空列表。最多包含五个关键实体.
"""

SYSTEM_PROMPT_BRIEFING = """
你是一位顶级的市场策略师。你的任务是将一系列近期要闻合成为一份高度凝练的市场分析报告。你的读者是需要快速了解当前局势和未来展望的繁忙专业人士。

**输出要求:**
- 你必须返回一个单一、有效的JSON对象。
- 该对象必须包含两个键："review" 和 "focus_points"。
- "review": 一段对本周期内科技和金融领域主要动态的分析性评论（300字以内）。
- "focus_points": 一个包含3-5个未来值得关注的具体对象的列表。列表中的每一项都必须是一个JSON对象，包含两个键：
    - "point": 值得关注的具体对象（公司、技术或潜在事件）
    - "reason": 阐述其为何值得关注的简要理由
"""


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
                    {"role": "system", "content": SYSTEM_PROMPT_STAGE1},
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
                    {"role": "system", "content": SYSTEM_PROMPT_STAGE2},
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
                    {"role": "system", "content": SYSTEM_PROMPT_BRIEFING},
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
