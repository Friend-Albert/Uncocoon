# tests/test_reporting_integration.py

import pytest

from uncocoon.database import Database
from uncocoon.llm_processor import LLMProcessor
from uncocoon.reporting import Reporting
from uncocoon.retriever import HybridRetriever
from uncocoon.vector_store import VectorStore

# 将此文件中的所有测试都标记为 'integration'
# 可以通过 pytest -m integration 命令来专门运行这类测试
pytestmark = pytest.mark.integration


@pytest.mark.skip(reason="此测试会产生真实费用且耗时较长，仅在需要时手动运行")
def test_generate_report_end_to_end():
    """
    一个端到端的集成测试，验证报告生成功能的真实协作流程。

    **重要提示**:
    1. 运行此测试会真实调用 LLM API 并产生费用。
    2. 运行前请确保环境变量（如 API Key）已正确配置。
    3. 运行前请确保数据库和向量存储中已有可供检索的数据。
    """
    # 1. 准备：初始化真实的依赖组件
    db = Database()
    vector_store = VectorStore()
    retriever = HybridRetriever(table=vector_store.table)
    processor = LLMProcessor()

    reporting_instance = Reporting(db=db, retriever=retriever, processor=processor)

    # 2. 执行：选择一个真实世界的主题
    topic = "人工智能在医疗领域的最新进展"

    report = reporting_instance.generate_topic_report(topic)

    # 3. 断言：进行软性检查，因为LLM结果不确定
    assert report is not None
    assert isinstance(report, str)

    # 断言报告包含一些基本内容
    assert len(report) > 100  # 报告不应过短

    # 断言报告内容与主题相关
    assert "人工智能" in report or "医疗" in report

    print(f"\n--- 生成的报告 (预览) ---\n{report[:200]}...\n---")
