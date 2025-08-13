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

    def __init__(self, initial_stats: Optional[Dict[str, Any]] = None):
        """
        初始化 LLMProcessor 实例。

        Args:
            initial_stats (Optional[Dict[str, Any]]): 用于初始化统计信息的可选字典。
                         格式应为: {'total_usage': {...}, 'article_stats': {...}}
        """
        # --- 修复 newspaper3k 的临时目录问题 ---
        newspaper_cache_dir = "/tmp/.newspaper_scraper/"
        if not os.path.exists(newspaper_cache_dir):
            try:
                os.makedirs(newspaper_cache_dir, exist_ok=True)
                logger.info(
                    f"已成功创建 newspaper3k 所需的临时目录: {newspaper_cache_dir}"
                )
            except OSError as e:
                logger.warning(
                    f"创建 newspaper3k 临时目录 {newspaper_cache_dir} 失败: {e}"
                )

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

        # 初始化统计信息
        if initial_stats:
            self.total_usage = initial_stats["total_usage"]
            self.article_stats = initial_stats["article_stats"]
        else:
            self.total_usage = {"prompt_tokens": 0, "completion_tokens": 0}
            self.article_stats = {"ignore": 0, "low": 0, "medium": 0, "high": 0}

        # 加载文章处理提示
        self.system_prompt_stage1 = self._load_prompt("system_prompt_stage1.txt")
        self.system_prompt_stage2 = self._load_prompt("system_prompt_stage2.txt")

        # 加载简报生成三阶段提示
        self.prompt_clustering_stage1 = self._load_prompt(
            "stage1_clustering_prompt.txt"
        )
        self.prompt_briefing_stage2 = self._load_prompt("stage2_briefing_prompt.txt")
        self.prompt_refinement_stage3 = self._load_prompt(
            "stage3_refinement_prompt.txt"
        )

        # 新增：加载孤儿实体聚类分析提示
        self.prompt_cluster_naming = self._load_prompt("prompt_cluster_naming.txt")
        self.prompt_cluster_interpretation = self._load_prompt(
            "prompt_cluster_interpretation.txt"
        )

        # 新增：加载聚类连贯性检查提示
        self.prompt_cluster_coherence_check = self._load_prompt(
            "prompt_cluster_coherence_check.txt"
        )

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
                logger.debug(f"{article['title']}-不重要-{usage1.total_tokens} tokens")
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
        embeddings = self.get_embeddings([text])
        return embeddings[0] if embeddings else None

    def get_embeddings(self, texts: List[str]) -> Optional[List[List[float]]]:
        """
        为给定文本列表生成 embedding 向量列表。
        """
        try:
            embedding_config = get_config_manager().get("embedding_model", {})
            model_name = embedding_config.get("model_name")
            if not model_name:
                raise LLMConnectionError("Embedding 模型名称未在配置中找到。")

            response = self.client.embeddings.create(input=texts, model=model_name)
            return [d.embedding for d in response.data]
        except Exception as e:
            logger.error(f"生成 embedding 时出错: {e}")
            return None

    def generate_briefing_analysis(
        self,
        articles: List[Dict[str, Any]],
        override_stage1_prompt: Optional[str] = None,
        override_stage2_prompt: Optional[str] = None,
        override_stage3_prompt: Optional[str] = None,
    ) -> Optional[Dict[str, Any]]:
        """
        对一个周期内的重要新闻进行宏观总结和未来展望。
        采用“主题聚合 -> 草稿生成 -> 精炼定稿”的三阶段工作流。
        允许通过参数覆盖所有三个核心提示词，以支持评估和实验。
        """
        logger.info("启动三阶段简报生成流程...")

        # --- 准备原始材料和确定提示词 ---
        try:
            # 为了向后兼容和提供上下文，我们同时准备两种格式的原始材料
            article_summaries = "\n".join(
                [
                    f"- {a['title']} ({a.get('importance', 'N/A')}): {a['summary']}"
                    for a in articles
                ]
            )
            if not article_summaries:
                logger.warning("没有提供用于生成简报的文章。")
                return None

            # 决定在本次运行中使用哪个提示词版本
            clustering_prompt_to_use = (
                override_stage1_prompt
                if override_stage1_prompt is not None
                else self.prompt_clustering_stage1
            )
            briefing_prompt_to_use = (
                override_stage2_prompt
                if override_stage2_prompt is not None
                else self.prompt_briefing_stage2
            )
            refinement_prompt_to_use = (
                override_stage3_prompt
                if override_stage3_prompt is not None
                else self.prompt_refinement_stage3
            )

        except Exception as e:
            logger.error(f"准备原始材料或确定提示词时出错: {e}", exc_info=True)
            return None

        # --- 阶段一: 主题聚合与洞察提炼 ---
        logger.debug("阶段一: 主题聚合与洞察提炼...")
        try:
            stage1_user_prompt = f"请根据以下新闻列表进行处理:\n\n{article_summaries}"
            response_stage1 = self.client.chat.completions.create(
                model=self.model_name,
                messages=[
                    {"role": "system", "content": clustering_prompt_to_use},
                    {"role": "user", "content": stage1_user_prompt},
                ],
                response_format={"type": "json_object"},
                temperature=0.2,
                timeout=1800,
            )
            stage1_result = json.loads(response_stage1.choices[0].message.content)
            thematic_insights = stage1_result.get("thematic_insights", [])
            usage1 = response_stage1.usage
            self.total_usage["prompt_tokens"] += usage1.prompt_tokens
            self.total_usage["completion_tokens"] += usage1.completion_tokens
        except Exception as e:
            logger.error(f"阶段一 (主题聚合) 执行失败: {e}", exc_info=True)
            return None

        # --- 阶段二: 基于洞察生成简报草稿 ---
        logger.debug("阶段二: 基于洞察生成简报草稿...")
        try:
            stage2_input = {
                "thematic_insights": thematic_insights,
                "original_news": article_summaries,  # 将原始新闻传入，供参考
            }
            stage2_user_prompt = json.dumps(stage2_input, ensure_ascii=False, indent=2)

            response_stage2 = self.client.chat.completions.create(
                model=self.model_name,
                messages=[
                    {"role": "system", "content": briefing_prompt_to_use},
                    {"role": "user", "content": stage2_user_prompt},
                ],
                response_format={"type": "json_object"},
                temperature=0.7,
                timeout=1800,
            )
            stage2_draft = json.loads(response_stage2.choices[0].message.content)
            usage2 = response_stage2.usage
            self.total_usage["prompt_tokens"] += usage2.prompt_tokens
            self.total_usage["completion_tokens"] += usage2.completion_tokens
        except Exception as e:
            logger.error(f"阶段二 (草稿生成) 执行失败: {e}", exc_info=True)
            return None

        # --- 阶段三: 精炼定稿 ---
        logger.debug("阶段三: 结合洞察与原文，精炼定稿...")
        try:
            stage3_input = {
                "stage1_thematic_insights": thematic_insights,
                "stage2_draft_output": stage2_draft,
                "original_news": article_summaries,
            }
            stage3_user_prompt = json.dumps(stage3_input, ensure_ascii=False, indent=2)

            response_stage3 = self.client.chat.completions.create(
                model=self.model_name,
                messages=[
                    {"role": "system", "content": refinement_prompt_to_use},
                    {"role": "user", "content": stage3_user_prompt},
                ],
                response_format={"type": "json_object"},
                temperature=0.5,
                timeout=1800,
            )
            final_report = json.loads(response_stage3.choices[0].message.content)
            usage3 = response_stage3.usage
            self.total_usage["prompt_tokens"] += usage3.prompt_tokens
            self.total_usage["completion_tokens"] += usage3.completion_tokens
            logger.info("三阶段简报生成流程成功完成。")
            return final_report
        except Exception as e:
            logger.error(f"阶段三 (精炼定稿) 执行失败: {e}", exc_info=True)
            logger.warning("最终精炼步骤失败，将直接返回第二阶段的草稿。")
            return stage2_draft

    def get_stat(self):
        return self.total_usage, self.article_stats

    def reset_stat(self):
        self.total_usage = {"prompt_tokens": 0, "completion_tokens": 0}
        self.article_stats = {"ignore": 0, "low": 0, "medium": 0, "high": 0}

    def get_trend_analysis_for_cluster(
        self, cluster_entities: List[str]
    ) -> Optional[Dict[str, Any]]:
        """
        对一个孤儿实体簇执行两步分析：命名和解读。

        Args:
            cluster_entities: 构成簇的实体名称列表。

        Returns:
            一个包含分析结果的字典，或在失败时返回None。
        """
        if not cluster_entities:
            return None

        logger.info(f"开始为包含 {len(cluster_entities)} 个实体的簇进行AI分析...")

        # --- 阶段一: 命名 ---
        try:
            logger.debug("趋势分析阶段一：命名...")
            # 为了节约token，只使用部分实体进行命名
            entities_for_naming = cluster_entities
            naming_prompt = json.dumps(entities_for_naming, ensure_ascii=False)

            response_naming = self.client.chat.completions.create(
                model=self.model_name,
                messages=[
                    {"role": "system", "content": self.prompt_cluster_naming},
                    {"role": "user", "content": naming_prompt},
                ],
                response_format={"type": "json_object"},
                temperature=0.1,
                timeout=1800,
            )
            naming_result = json.loads(response_naming.choices[0].message.content)
            proposed_name = naming_result.get("proposed_name")

            if not proposed_name:
                logger.error("AI未能为簇生成有效名称。")
                return None

            logger.info(f"成功为簇命名: '{proposed_name}'")

        except Exception as e:
            logger.error(f"趋势命名阶段失败: {e}", exc_info=True)
            return None

        # --- 阶段二: 解读 ---
        try:
            logger.debug("趋势分析阶段二：解读...")
            interpretation_input = {
                "trend_name": proposed_name,
                "core_entities": cluster_entities,  # 使用全部实体以提供完整上下文
            }
            interpretation_prompt = json.dumps(
                interpretation_input, ensure_ascii=False, indent=2
            )

            response_interpretation = self.client.chat.completions.create(
                model=self.model_name,
                messages=[
                    {
                        "role": "system",
                        "content": self.prompt_cluster_interpretation,
                    },
                    {"role": "user", "content": interpretation_prompt},
                ],
                response_format={"type": "json_object"},
                temperature=0.5,
                timeout=1800,
            )
            interpretation_result = json.loads(
                response_interpretation.choices[0].message.content
            )
            insight_summary = interpretation_result.get("insight_summary")

            if not insight_summary:
                logger.error("AI未能为趋势生成有效解读。")
                return None

            logger.info("成功为趋势生成解读摘要。")

        except Exception as e:
            logger.error(f"趋势解读阶段失败: {e}", exc_info=True)
            return None

        # --- 整合并返回最终结果 ---
        final_analysis = {
            "proposed_name": proposed_name,
            "insight_summary": insight_summary,
            "core_entities": cluster_entities,
        }
        return final_analysis

    def is_cluster_coherent(self, cluster_entities: List[str]) -> Tuple[bool, str]:
        """
        使用LLM预审一个实体簇，判断其是否在语义上连贯。

        Args:
            cluster_entities: 构成簇的实体名称列表。

        Returns:
            一个元组 (is_coherent, reason)。
            is_coherent为布尔值，reason为LLM给出的判断理由。
        """
        if not cluster_entities:
            return False, "实体列表为空。"

        try:
            entities_for_check = cluster_entities
            prompt = json.dumps(entities_for_check, ensure_ascii=False)

            response = self.client.chat.completions.create(
                model=self.model_name,
                messages=[
                    {"role": "system", "content": self.prompt_cluster_coherence_check},
                    {"role": "user", "content": prompt},
                ],
                response_format={"type": "json_object"},
                temperature=0.0,  # 使用低温确保判断的稳定性
                timeout=1800,
            )

            result = json.loads(response.choices[0].message.content)
            is_coherent = result.get("is_coherent", False)
            reason = result.get("reason", "未能获取判断理由。")

            return is_coherent, reason

        except Exception as e:
            logger.error(f"检查簇的连贯性时失败: {e}", exc_info=True)
            # 默认返回不连贯，避免下游处理无效簇
            return False, f"检查过程中发生异常: {e}"
