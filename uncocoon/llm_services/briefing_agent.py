# /Users/carpediem/project/Uncocoon/uncocoon/llm_services/briefing_agent.py
import json
import os
from typing import Any, Dict, List, Optional, Tuple

from uncocoon.llm_services.core_llm_client import CoreLLMClient
from uncocoon.logger_config import logger


class BriefingAgent:
    """
    一个专门负责生成多阶段分析简报的智能体。
    """

    def __init__(self, llm_client: CoreLLMClient):
        """
        初始化 BriefingAgent。

        Args:
            llm_client (CoreLLMClient): 用于与 LLM API 通信的客户端实例。
        """
        self.llm_client = llm_client

        # BriefingAgent 自行加载其所需的提示
        self.prompt_clustering_stage1 = self._load_prompt("stage1_clustering_prompt.txt")
        self.prompt_briefing_stage2 = self._load_prompt("stage2_briefing_prompt.txt")
        self.prompt_refinement_stage3 = self._load_prompt("stage3_refinement_prompt.txt")

    def _load_prompt(self, file_name: str) -> str:
        """从 prompts 目录加载提示。"""
        prompts_dir = os.path.join(os.path.dirname(__file__), "..", "prompts")
        prompt_path = os.path.join(prompts_dir, file_name)
        try:
            with open(prompt_path, "r", encoding="utf-8") as f:
                return f.read()
        except FileNotFoundError as e:
            raise FileNotFoundError(f"Prompt file not found at path: {prompt_path}") from e

    def generate_analysis(
        self,
        articles: List[Dict[str, Any]],
        override_stage1_prompt: Optional[str] = None,
        override_stage2_prompt: Optional[str] = None,
        override_stage3_prompt: Optional[str] = None,
    ) -> Tuple[Optional[Dict[str, Any]], Optional[Dict[str, int]]]:
        """
        对一个周期内的重要新闻进行宏观总结和未来展望。
        采用“主题聚合 -> 草稿生成 -> 精炼定稿”的三阶段工作流。

        Returns:
            Tuple: (最终报告字典, 本次调用总usage)
        """
        logger.info("BriefingAgent: 启动三阶段简报生成流程...")
        total_usage = {"prompt_tokens": 0, "completion_tokens": 0}

        # --- 准备原始材料和确定提示词 ---
        try:
            article_summaries = "\n".join(
                [f"- {a['title']} ({a.get('importance', 'N/A')}): {a['summary']}" for a in articles]
            )
            if not article_summaries:
                logger.warning("BriefingAgent: 没有提供用于生成简报的文章。")
                return None, total_usage

            clustering_prompt_to_use = (
                override_stage1_prompt if override_stage1_prompt is not None else self.prompt_clustering_stage1
            )
            briefing_prompt_to_use = (
                override_stage2_prompt if override_stage2_prompt is not None else self.prompt_briefing_stage2
            )
            refinement_prompt_to_use = (
                override_stage3_prompt if override_stage3_prompt is not None else self.prompt_refinement_stage3
            )

        except Exception as e:
            logger.error(f"BriefingAgent: 准备材料时出错: {e}", exc_info=True)
            return None, total_usage

        # --- 阶段一: 主题聚合与洞察提炼 ---
        logger.debug("BriefingAgent: 阶段一: 主题聚合...")
        try:
            stage1_user_prompt = f"请根据以下新闻列表进行处理:\n\n{article_summaries}"
            response_stage1 = self.llm_client.chat_completion(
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
            total_usage["prompt_tokens"] += usage1.prompt_tokens
            total_usage["completion_tokens"] += usage1.completion_tokens
        except Exception as e:
            logger.error(f"BriefingAgent: 阶段一失败: {e}", exc_info=True)
            return None, total_usage

        # --- 阶段二: 基于洞察生成简报草稿 ---
        logger.debug("BriefingAgent: 阶段二: 生成草稿...")
        try:
            stage2_input = {
                "thematic_insights": thematic_insights,
                "original_news": article_summaries,
            }
            stage2_user_prompt = json.dumps(stage2_input, ensure_ascii=False, indent=2)

            response_stage2 = self.llm_client.chat_completion(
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
            total_usage["prompt_tokens"] += usage2.prompt_tokens
            total_usage["completion_tokens"] += usage2.completion_tokens
        except Exception as e:
            logger.error(f"BriefingAgent: 阶段二失败: {e}", exc_info=True)
            return None, total_usage

        # --- 阶段三: 精炼定稿 ---
        logger.debug("BriefingAgent: 阶段三: 精炼定稿...")
        try:
            stage3_input = {
                "stage1_thematic_insights": thematic_insights,
                "stage2_draft_output": stage2_draft,
                "original_news": article_summaries,
            }
            stage3_user_prompt = json.dumps(stage3_input, ensure_ascii=False, indent=2)

            response_stage3 = self.llm_client.chat_completion(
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
            total_usage["prompt_tokens"] += usage3.prompt_tokens
            total_usage["completion_tokens"] += usage3.completion_tokens
            logger.info("BriefingAgent: 三阶段简报生成流程成功完成。")
            return final_report, total_usage
        except Exception as e:
            logger.error(f"BriefingAgent: 阶段三失败: {e}", exc_info=True)
            logger.warning("BriefingAgent: 最终精炼步骤失败，将直接返回第二阶段的草稿。")
            return stage2_draft, total_usage
