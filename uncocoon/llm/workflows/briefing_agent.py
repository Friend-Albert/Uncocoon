# /Users/carpediem/project/Uncocoon/uncocoon/llm/workflows/briefing_agent.py
import json
import os
from collections import OrderedDict
from typing import Any, Dict, List, Optional, Tuple

from uncocoon.llm.langchain_client import LangChainLLMClient
from uncocoon.logger_config import logger


class BriefingAgent:
    """
    基于 LangChain 客户端的三阶段简报生成 Agent。
    """

    def __init__(self, llm_client: LangChainLLMClient):
        self.llm_client = llm_client
        self.prompt_clustering_stage1 = self._load_prompt("stage1_clustering_prompt.txt")
        self.prompt_briefing_stage2 = self._load_prompt("stage2_briefing_prompt.txt")
        self.prompt_refinement_stage3 = self._load_prompt("stage3_refinement_prompt.txt")
        self._stage1_cache: OrderedDict[str, Dict[str, Any]] = OrderedDict()
        self._cache_max = 10
        self._last_stage1_payload: Optional[Dict[str, Any]] = None

    def _load_prompt(self, file_name: str) -> str:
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

    def _acc(self, total_usage: Dict[str, int], current: Dict[str, int]):
        total_usage["prompt_tokens"] += current.get("prompt_tokens", 0)
        total_usage["completion_tokens"] += current.get("completion_tokens", 0)

    def generate_analysis(
        self,
        articles: List[Dict[str, Any]],
        override_stage1_prompt: Optional[str] = None,
        override_stage2_prompt: Optional[str] = None,
        override_stage3_prompt: Optional[str] = None,
    ) -> Tuple[Optional[Dict[str, Any]], Optional[Dict[str, int]]]:
        """
        采用“主题聚合 -> 草稿生成 -> 精炼定稿”的三阶段工作流。
        """
        logger.debug("BriefingAgent: 启动三阶段简报生成流程...")
        total_usage = {"prompt_tokens": 0, "completion_tokens": 0}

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

        # 阶段一
        logger.debug("BriefingAgent: 阶段一: 主题聚合...")
        cache_key = str(hash(article_summaries))
        if cache_key in self._stage1_cache:
            cached = self._stage1_cache.pop(cache_key)
            thematic_insights = cached["thematic_insights"]
            logger.debug("BriefingAgent: 使用阶段一缓存结果。")
        else:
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
                stage1_result = json.loads(response_stage1.content)
                thematic_insights = stage1_result.get("thematic_insights", [])
                self._acc(total_usage, self._extract_usage(response_stage1))
                self._stage1_cache[cache_key] = {"thematic_insights": thematic_insights}
                if len(self._stage1_cache) > self._cache_max:
                    self._stage1_cache.popitem(last=False)
                self._last_stage1_payload = {
                    "article_summaries": article_summaries,
                    "thematic_insights": thematic_insights,
                }
            except Exception as e:
                logger.error(f"BriefingAgent: 阶段一失败: {e}", exc_info=True)
                self._last_stage1_payload = None
                return None, total_usage

        # 阶段二
        logger.debug("BriefingAgent: 阶段二: 生成草稿...")
        try:
            stage2_input = {"thematic_insights": thematic_insights, "original_news": article_summaries}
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
            stage2_draft = json.loads(response_stage2.content)
            self._acc(total_usage, self._extract_usage(response_stage2))
        except Exception as e:
            logger.error(f"BriefingAgent: 阶段二失败: {e}", exc_info=True)
            logger.warning("BriefingAgent: 阶段二失败，返回阶段一的聚合结果作为草稿。")
            try:
                from uncocoon.metrics import metrics

                metrics.record_degradation("briefing.stage2_fallback")
            except Exception:
                pass
            self._last_stage1_payload = None
            return {"thematic_insights": thematic_insights}, total_usage

        # 阶段三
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
            final_report = json.loads(response_stage3.content)
            self._acc(total_usage, self._extract_usage(response_stage3))
            logger.info("BriefingAgent: 三阶段简报生成流程完成。")
            return final_report, total_usage
        except Exception as e:
            logger.error(f"BriefingAgent: 阶段三失败: {e}", exc_info=True)
            logger.warning("BriefingAgent: 最终精炼步骤失败，将直接返回第二阶段的草稿。")
            try:
                from uncocoon.metrics import metrics

                metrics.record_degradation("briefing.stage3_fallback")
            except Exception:
                pass
            self._last_stage1_payload = None
            return stage2_draft, total_usage

    def get_last_stage1_payload(self) -> Optional[Dict[str, Any]]:
        """获取最近一次阶段一的输入/输出，用于记忆写入。"""
        return self._last_stage1_payload
