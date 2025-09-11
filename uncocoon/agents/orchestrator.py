"""
定义 Orchestrator，负责组建和驱动整个 Agent 团队。
"""

import os  # 新增导入
from typing import AsyncIterable, Dict

from jinja2 import Template  # 新增导入
from tavily import TavilyClient

from uncocoon.agents.supervisor import Supervisor
from uncocoon.agents.worker import Worker
from uncocoon.agents.workers.gap_analysis_worker import GapAnalysisWorker
from uncocoon.agents.workers.knowledge_base_worker import KnowledgeBaseWorker
from uncocoon.agents.workers.llm_generator_worker import LLMGeneratorWorker
from uncocoon.agents.workers.web_search_worker import WebSearchWorker
from uncocoon.config import get_config_manager
from uncocoon.llm.client import CoreLLMClient
from uncocoon.models.events import BaseEvent, OutputTextEvent
from uncocoon.services.retriever import HybridRetriever
from uncocoon.state.deep_search_state import DeepSearchState
from uncocoon.state.global_state import GlobalState
from uncocoon.storage.vector_store import VectorStore


class DeepSearchOrchestrator:
    """
    深度搜索的总指挥官 (Orchestrator)。

    它负责在系统启动时，实例化所有需要的 Agent (Supervisor 和 Workers)，
    并将它们组装成一个完整的、可执行的团队。
    它对外提供一个简单的 `astream` 接口来启动一个完整的深度研究任务。
    """

    def _load_prompt(self, file_name: str) -> str:
        """从 prompts 目录加载提示。"""
        prompts_dir = os.path.join(os.path.dirname(__file__), "..", "prompts")
        prompt_path = os.path.join(prompts_dir, file_name)
        try:
            with open(prompt_path, "r", encoding="utf-8") as f:
                return f.read()
        except FileNotFoundError as e:
            raise FileNotFoundError(f"Prompt file not found at path: {prompt_path}") from e

    def __init__(self):
        # 1. 获取配置
        config = get_config_manager()
        supervisor_model = config.get("text_model").get("model_name")
        generator_model = config.get("text_model").get("model_name")

        if not supervisor_model or not generator_model:
            raise ValueError("文本模型名称未在配置中找到 (text_model.model_name)。")

        # 2. 初始化核心服务
        self.llm_client = CoreLLMClient()

        # 初始化 TavilyClient
        tavily_api_key = config.get("tavily_api_key")
        if not tavily_api_key:
            raise ValueError("Tavily API key 未在配置中找到 (tavily_api_key)")
        self.tavily_client = TavilyClient(api_key=tavily_api_key)

        # 初始化 VectorStore 和 HybridRetriever
        # VectorStore 会从 get_config_manager() 中自动加载配置
        vector_store = VectorStore()
        self.retriever = HybridRetriever(vector_store=vector_store)

        # 加载 LLM 生成专家的系统提示
        llm_generator_system_prompt = self._load_prompt("system_prompt_report_generation.txt")
        gap_analysis_prompt = self._load_prompt("prompt_gap_analysis.txt")

        # 3. "招募" (实例化) 所有专家 Worker
        kb_worker = KnowledgeBaseWorker(retriever=self.retriever)
        web_worker = WebSearchWorker(client=self.tavily_client)
        gap_worker = GapAnalysisWorker(llm_client=self.llm_client, system_prompt=gap_analysis_prompt)
        # LLM 生成专家需要一个 LLM 客户端实例和系统提示
        llm_gen_worker = LLMGeneratorWorker(
            llm_client=self.llm_client,
            llm_model=generator_model,
            system_prompt=llm_generator_system_prompt,  # 传入系统提示
        )

        workers: Dict[str, Worker] = {
            kb_worker.name: kb_worker,
            web_worker.name: web_worker,
            llm_gen_worker.name: llm_gen_worker,
            gap_worker.name: gap_worker,
        }

        # 4. "任命" (实例化) Supervisor，并赋予其团队和核心工具
        # 加载 Supervisor 的规划提示模板

        decompose_prompt_str = self._load_prompt("prompt_planning_decompose.txt")
        decompose_prompt_template = Template(decompose_prompt_str)

        self.supervisor = Supervisor(
            llm_client=self.llm_client,
            llm_model=supervisor_model,
            workers=workers,
            planning_decompose_prompt_template=decompose_prompt_template,  # Pass the template
            # dynamic_planning=True, # V1版我们使用静态规划
        )

    async def astream(self, topic: str, stop_before_task=None) -> AsyncIterable[BaseEvent]:
        """
        启动一次深度研究任务的流式执行。

        Args:
            topic: 用户输入的研究主题。
            stop_before_task: (可选) 指定一个任务类型字符串，流程将在此类任务执行前停止。

        Yields:
            执行过程中产生的各种事件。
        """
        # 1. 初始化本次任务的全局状态
        initial_state = GlobalState(custom_state=DeepSearchState(root_task=topic))

        # 2. 启动 Supervisor 的核心循环，并流式返回其所有事件
        async for event in self.supervisor.astream(global_state=initial_state, stop_before_task=stop_before_task):
            yield event

    async def run(self, topic: str, stop_before_task=None) -> str:
        """
        执行一次完整的深度研究任务，并直接返回最终的报告字符串。

        这是一个便捷方法，封装了 astream 的流式处理逻辑。

        Args:
            topic: 用户输入的研究主题。
            stop_before_task: (可选) 指定一个任务类型字符串，流程将在此类任务执行前停止。
                              如果设置此参数，方法可能返回空字符串，因为流程未完整执行。

        Returns:
            最终生成的综合报告全文。
        """
        final_report = ""
        async for event in self.astream(topic=topic, stop_before_task=stop_before_task):
            if isinstance(event, OutputTextEvent):
                # 持续覆盖，最终保留最后一个文本事件的内容
                final_report = event.delta

        return final_report
