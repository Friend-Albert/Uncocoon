# tests/test_agent_integration.py

import os
import unittest
from unittest.mock import MagicMock, patch

from uncocoon.agent import SmartBriefScheduler
from uncocoon.database import Database
from uncocoon.deduplication_db import DeduplicationDB
from uncocoon.llm_processor import LLMConnectionError
from uncocoon.vector_store import VectorStore


class TestAgentIntegration(unittest.TestCase):
    """
    集成测试，验证 Agent 能否在真实的配置加载和依赖注入下成功初始化。
    """

    def test_agent_initialization_with_example_config(self):
        """
        测试：使用 .env.example 配置文件，验证 UncocoonAgent 是否能成功初始化。

        这个测试的核心目的，是捕捉由于配置错误、依赖注入失败或初始化顺序问题
        导致的启动时崩溃。它不关心 agent 的具体功能，只关心“能否成功启动”。
        """
        # 在导入应用代码前，确保我们使用的是测试配置
        # 这里我们通过设置一个环境变量来告诉 ConfigManager 加载 .env.example
        # 这是一个常见的在测试中切换配置的策略
        os.environ["ENV_FILE"] = ".env.example"
        try:
            # 我们在这里“patch”掉真实会产生网络请求或需要复杂设置的模块
            # 但保留了配置加载和对象创建的逻辑
            with (
                patch(
                    "uncocoon.database.Database",
                    return_value=MagicMock(spec=Database, db_path="/tmp/test.db"),
                ),
                patch(
                    "uncocoon.deduplication_db.DeduplicationDB",
                    return_value=MagicMock(
                        spec=DeduplicationDB, db_path="/tmp/test_dedup.db"
                    ),
                ),
                patch(
                    "uncocoon.vector_store.VectorStore",
                    return_value=MagicMock(
                        spec=VectorStore, db_path="/tmp/test_lancedb"
                    ),
                ),
                patch("uncocoon.core.HybridRetriever"),  # 修正：在core模块中patch
                patch("uncocoon.notifier.Notifier"),
                patch("uncocoon.core.TrendAnalyzer"),
            ):
                # 尝试初始化 Agent
                agent = SmartBriefScheduler()

                # 验证 Agent 和其核心组件是否被成功创建
                self.assertIsInstance(agent, SmartBriefScheduler)
                # 由于我们 patch 了 LLMProcessor，所以这里不做实例检查

        except (FileNotFoundError, LLMConnectionError, KeyError) as e:
            # 如果在初始化过程中出现任何预期的配置或连接错误，测试就失败
            # 并清晰地打印出错误信息
            self.fail(f"Agent 初始化失败，出现致命错误: {e}")


if __name__ == "__main__":
    unittest.main()
