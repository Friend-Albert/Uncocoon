# /Users/carpediem/project/Uncocoon/uncocoon/llm/trend_agent.py
import json
import os
from typing import Any, Dict, List, Optional, Tuple

from uncocoon.llm.langchain_client import LangChainLLMClient
from uncocoon.logger_config import logger


class TrendAgent:
    """
    一个专门负责分析、命名和验证新兴趋势（实体簇）的智能体。
    """

    def __init__(self, llm_client: LangChainLLMClient):
        """
        初始化 TrendAgent。
        """
        self.llm_client = llm_client

        # TrendAgent 自行加载其所需的提示
        self.prompt_cluster_naming = self._load_prompt("prompt_cluster_naming.txt")
        self.prompt_cluster_interpretation = self._load_prompt("prompt_cluster_interpretation.txt")
        self.prompt_cluster_coherence_check = self._load_prompt("prompt_cluster_coherence_check.txt")

    def _load_prompt(self, file_name: str) -> str:
        """从 prompts 目录加载提示。"""
        prompts_dir = os.path.join(os.path.dirname(__file__), "../..", "prompts")
        prompt_path = os.path.join(prompts_dir, file_name)
        try:
            with open(prompt_path, "r", encoding="utf-8") as f:
                return f.read()
        except FileNotFoundError as e:
            raise FileNotFoundError(f"Prompt file not found at path: {prompt_path}") from e

    def _extract_usage(self, message: Any) -> Dict[str, int]:
        metadata = getattr(message, "response_metadata", {}) or {}
        token_usage = metadata.get("token_usage") or metadata.get("usage") or {}
        return {
            "prompt_tokens": token_usage.get("prompt_tokens", token_usage.get("input_tokens", 0)) or 0,
            "completion_tokens": token_usage.get("completion_tokens", token_usage.get("output_tokens", 0)) or 0,
        }

    def get_trend_analysis_for_cluster(self, cluster_entities: List[str]) -> Optional[Dict[str, Any]]:
        """
        对一个孤儿实体簇执行两步分析：命名和解读。
        """
        if not cluster_entities:
            return None

        logger.info(f"TrendAgent: 开始为包含 {len(cluster_entities)} 个实体的簇进行AI分析...")

        # --- 阶段一: 命名 ---
        try:
            logger.debug("TrendAgent: 趋势分析阶段一：命名...")
            entities_for_naming = cluster_entities
            naming_prompt = json.dumps(entities_for_naming, ensure_ascii=False)

            response_naming = self.llm_client.chat_completion(
                messages=[
                    {"role": "system", "content": self.prompt_cluster_naming},
                    {"role": "user", "content": naming_prompt},
                ],
                response_format={"type": "json_object"},
                temperature=0.1,
                timeout=1800,
            )
            naming_result = json.loads(response_naming.content)
            proposed_name = naming_result.get("proposed_name")

            if not proposed_name:
                logger.error("TrendAgent: AI未能为簇生成有效名称。")
                return None

            logger.info(f"TrendAgent: 成功为簇命名: '{proposed_name}'")

        except Exception as e:
            logger.error(f"TrendAgent: 趋势命名阶段失败: {e}", exc_info=True)
            return None

        # --- 阶段二: 解读 ---
        try:
            logger.debug("TrendAgent: 趋势分析阶段二：解读...")
            interpretation_input = {
                "trend_name": proposed_name,
                "core_entities": cluster_entities,
            }
            interpretation_prompt = json.dumps(interpretation_input, ensure_ascii=False, indent=2)

            response_interpretation = self.llm_client.chat_completion(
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
            interpretation_result = json.loads(response_interpretation.content)
            insight_summary = interpretation_result.get("insight_summary")

            if not insight_summary:
                logger.error("TrendAgent: AI未能为趋势生成有效解读。")
                return None

            logger.info("TrendAgent: 成功为趋势生成解读摘要。")

        except Exception as e:
            logger.error(f"TrendAgent: 趋势解读阶段失败: {e}", exc_info=True)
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
        """
        if not cluster_entities:
            return False, "实体列表为空。"

        try:
            entities_for_check = cluster_entities
            prompt = json.dumps(entities_for_check, ensure_ascii=False)

            response = self.llm_client.chat_completion(
                messages=[
                    {"role": "system", "content": self.prompt_cluster_coherence_check},
                    {"role": "user", "content": prompt},
                ],
                response_format={"type": "json_object"},
                temperature=0.0,
                timeout=1800,
            )

            result = json.loads(response.content)
            is_coherent = result.get("is_coherent", False)
            reason = result.get("reason", "未能获取判断理由。")

            return is_coherent, reason

        except Exception as e:
            logger.error(f"TrendAgent: 检查簇的连贯性时失败: {e}", exc_info=True)
            return False, f"检查过程中发生异常: {e}"
