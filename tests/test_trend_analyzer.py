# tests/test_trend_analyzer.py

import os
import pickle
import unittest
from unittest.mock import MagicMock, patch

# 导入 numpy 用于创建模拟向量
# 导入被测试的模块
from uncocoon.trend_analyzer import (
    BATCH_SIZE,
    EMBEDDINGS_PATH,
    SIMILARITY_THRESHOLD,
    UNMATCHED_ENTITIES_PATH,
    TrendAnalyzer,
)

# 模拟一些行业嵌入数据
# 确保向量之间有足够的区分度，以便测试阈值
MOCK_INDUSTRY_EMBEDDINGS = {
    "人工智能与算法": [1.0, 0.0, 0.0, 0.0],
    "半导体与集成电路": [0.0, 1.0, 0.0, 0.0],
    "新能源技术": [0.0, 0.0, 1.0, 0.0],
    "大消费与零售": [0.0, 0.0, 0.0, 1.0],
}

# 模拟一些实体嵌入数据
# 假设这些是LLMProcessor返回的嵌入
MOCK_ENTITY_EMBEDDINGS = {
    "GPT-4": [0.9, 0.0, 0.0, 0.0],  # 强匹配人工智能
    "英伟达": [0.0, 0.9, 0.0, 0.0],  # 强匹配半导体
    "特斯拉": [0.0, 0.0, 0.9, 0.0],  # 强匹配新能源
    "茅台": [0.0, 0.0, 0.0, 0.9],  # 强匹配大消费
    "智能零售": [
        0.7,
        0.0,
        0.0,
        0.7,
    ],  # 匹配人工智能与算法，大消费与零售 (相似度约0.707)
    "未知实体A": [0.0, 0.0, 0.0, 0.0],  # 不匹配任何行业，设置为零向量
    "未知实体B": [0.0, 0.0, 0.0, 0.0],  # 不匹配任何行业，设置为零向量
}


class TestTrendAnalyzer(unittest.TestCase):
    def setUp(self):
        # 保存原始的 os.path.exists 函数
        self._original_os_path_exists = os.path.exists

        # 创建一个临时的 industry_embeddings.pkl 文件
        # 直接使用实际路径，因为TrendAnalyzer会去那里找
        self.temp_embeddings_path = EMBEDDINGS_PATH
        with open(self.temp_embeddings_path, "wb") as f:
            pickle.dump(MOCK_INDUSTRY_EMBEDDINGS, f)

        # 模拟 LLMProcessor
        self.mock_llm_processor = MagicMock()

        # 模拟 get_embeddings 方法，使其根据输入的实体文本返回预设的嵌入
        def mock_get_embeddings(texts):
            # 确保所有请求的实体都在 MOCK_ENTITY_EMBEDDINGS 中
            return [MOCK_ENTITY_EMBEDDINGS[text] for text in texts]

        self.mock_llm_processor.get_embeddings.side_effect = mock_get_embeddings

        # 模拟 Database
        self.mock_db = MagicMock()
        # 模拟 increment_trend_score 方法，我们只关心它是否被调用
        self.mock_db.increment_trend_score.return_value = None

        # patch os.path.exists
        self.patch_os_path_exists = patch("os.path.exists")
        self.mock_os_path_exists = self.patch_os_path_exists.start()

        # 确保 EMBEDDINGS_PATH 存在，对于其他路径调用原始的 os.path.exists
        def side_effect_func(path):
            return path == EMBEDDINGS_PATH or self._original_os_path_exists(path)

        self.mock_os_path_exists.side_effect = side_effect_func

        # 清理可能存在的孤儿实体文件
        if self._original_os_path_exists(UNMATCHED_ENTITIES_PATH):
            os.remove(UNMATCHED_ENTITIES_PATH)

        # 每次测试前重新初始化 TrendAnalyzer
        llm_processor_mock = self.mock_llm_processor
        with patch(
            "uncocoon.trend_analyzer.LLMProcessor", return_value=llm_processor_mock
        ):
            self.analyzer = TrendAnalyzer(db=self.mock_db)

    def tearDown(self):
        # 停止 patch，恢复原始的 os.path.exists
        self.patch_os_path_exists.stop()

        # 清理临时的 industry_embeddings.pkl 文件
        if self._original_os_path_exists(self.temp_embeddings_path):
            os.remove(self.temp_embeddings_path)
        # 清理孤儿实体文件
        if self._original_os_path_exists(UNMATCHED_ENTITIES_PATH):
            os.remove(UNMATCHED_ENTITIES_PATH)

    def test_initialization(self):
        # 验证初始化时是否正确加载了行业嵌入
        self.assertIsNotNone(self.analyzer.industry_embeddings)
        actual_len = len(self.analyzer.industry_embeddings)
        expected_len = len(MOCK_INDUSTRY_EMBEDDINGS)
        self.assertEqual(actual_len, expected_len)
        self.assertIn("人工智能与算法", self.analyzer.industry_embeddings)
        self.assertIsInstance(self.analyzer.llm_processor, MagicMock)
        self.assertIsInstance(self.analyzer.db, MagicMock)
        self.assertEqual(self.analyzer.entity_buffer, [])
        self.assertEqual(self.analyzer.unmatched_buffer, {})

    def test_add_entity_and_batch_processing(self):
        # 测试 add_entity 是否正确添加实体到缓冲区
        self.analyzer.add_entity("测试实体1")
        self.assertEqual(len(self.analyzer.entity_buffer), 1)
        self.assertEqual(self.analyzer.entity_buffer[0], "测试实体1")

        # 填充缓冲区直到触发批处理
        # 减去已经添加的1个实体
        entities_to_add = BATCH_SIZE - 1
        # 为了让测试稳定，我们使用 MOCK_ENTITY_EMBEDDINGS 中存在的实体
        mock_entities = list(MOCK_ENTITY_EMBEDDINGS.keys())
        for i in range(entities_to_add):
            # 循环使用 mock 实体以避免超出范围
            self.analyzer.add_entity(mock_entities[i % len(mock_entities)])

        # 验证 _process_batch 是否被调用 (通过检查 mock_llm_processor.get_embeddings)
        # 并且 entity_buffer 是否被清空
        self.mock_llm_processor.get_embeddings.assert_called_once()
        self.assertEqual(len(self.analyzer.entity_buffer), 0)

    def test_find_best_match_successful(self):
        # 测试 _find_best_match 成功匹配的情况
        # 使用一个接近“人工智能与算法”的实体嵌入
        entity_embedding = MOCK_ENTITY_EMBEDDINGS["GPT-4"]
        matched_industries = self.analyzer._find_best_match(entity_embedding)

        self.assertIsInstance(matched_industries, list)
        self.assertEqual(len(matched_industries), 1)
        self.assertEqual(matched_industries[0][0], "人工智能与算法")
        # 确保得分高于阈值
        self.assertGreaterEqual(matched_industries[0][1], SIMILARITY_THRESHOLD)

    def test_find_best_match_unsuccessful(self):
        # 测试 _find_best_match 未能匹配的情况
        # 使用一个不匹配任何行业的实体嵌入
        entity_embedding = MOCK_ENTITY_EMBEDDINGS["未知实体A"]
        matched_industries = self.analyzer._find_best_match(entity_embedding)

        self.assertIsInstance(matched_industries, list)
        self.assertEqual(len(matched_industries), 0)  # 应该返回空列表

    def test_process_batch_with_mixed_entities(self):
        # 测试批处理中包含匹配和不匹配实体的情况
        # 实体列表：GPT-4 (AI), 英伟达 (半导体), 智能零售 (AI, 大消费),
        # 未知实体A, 特斯拉 (新能源), 未知实体B
        entities = ["GPT-4", "英伟达", "智能零售", "未知实体A", "特斯拉", "未知实体B"]
        for entity in entities:
            self.analyzer.add_entity(entity)

        # 手动触发批处理，因为实体数量可能不足 BATCH_SIZE
        self.analyzer._process_batch()

        # 验证数据库调用
        # GPT-4 -> 人工智能与算法 (1次)
        # 英伟达 -> 半导体与集成电路 (1次)
        # 智能零售 -> 人工智能与算法, 大消费与零售 (2次)
        # 特斯拉 -> 新能源技术 (1次)
        # 总共应该有 1+1+2+1 = 5 次调用
        self.assertEqual(self.mock_db.increment_trend_score.call_count, 5)

        # 验证具体调用
        # GPT-4 应该匹配到 人工智能与算法
        gpt4_embedding = MOCK_ENTITY_EMBEDDINGS["GPT-4"]
        gpt4_match = self.analyzer._find_best_match(gpt4_embedding)
        self.mock_db.increment_trend_score.assert_any_call(
            "人工智能与算法", gpt4_match[0][1]
        )
        # 英伟达 应该匹配到 半导体与集成电路
        nvidia_embedding = MOCK_ENTITY_EMBEDDINGS["英伟达"]
        nvidia_match = self.analyzer._find_best_match(nvidia_embedding)
        self.mock_db.increment_trend_score.assert_any_call(
            "半导体与集成电路", nvidia_match[0][1]
        )
        # 特斯拉 应该匹配到 新能源技术
        tesla_embedding = MOCK_ENTITY_EMBEDDINGS["特斯拉"]
        tesla_match = self.analyzer._find_best_match(tesla_embedding)
        self.mock_db.increment_trend_score.assert_any_call(
            "新能源技术", tesla_match[0][1]
        )

        # 智能零售应该匹配到 人工智能与算法 和 大消费与零售
        embedding = MOCK_ENTITY_EMBEDDINGS["智能零售"]
        matched_smart_retail = self.analyzer._find_best_match(embedding)
        self.assertEqual(len(matched_smart_retail), 2)
        # 确保这两个行业都被调用了
        match1_name, match1_score = matched_smart_retail[0]
        match2_name, match2_score = matched_smart_retail[1]
        self.mock_db.increment_trend_score.assert_any_call(match1_name, match1_score)
        self.mock_db.increment_trend_score.assert_any_call(match2_name, match2_score)

        # 验证孤儿实体缓冲区
        self.assertEqual(len(self.analyzer.unmatched_buffer), 2)
        self.assertIn("未知实体A", self.analyzer.unmatched_buffer)
        self.assertIn("未知实体B", self.analyzer.unmatched_buffer)

        # 验证实体缓冲区是否清空
        self.assertEqual(len(self.analyzer.entity_buffer), 0)

    def test_flush_unmatched_buffer(self):
        # 测试孤儿实体缓冲区写入文件
        # 使用字典赋值来代替 extend
        self.analyzer.unmatched_buffer["孤儿1"] = MOCK_ENTITY_EMBEDDINGS["未知实体A"]
        self.analyzer.unmatched_buffer["孤儿2"] = MOCK_ENTITY_EMBEDDINGS["未知实体B"]
        self.analyzer._flush_unmatched_buffer()

        self.assertEqual(len(self.analyzer.unmatched_buffer), 0)  # 缓冲区应该被清空
        self.assertTrue(self._original_os_path_exists(UNMATCHED_ENTITIES_PATH))

        # 验证 pickle 文件内容
        with open(UNMATCHED_ENTITIES_PATH, "rb") as f:
            content = pickle.load(f)
            self.assertIn("孤儿1", content)
            self.assertIn("孤儿2", content)
            self.assertEqual(len(content), 2)

    def test_shutdown(self):
        # 测试 shutdown 方法
        self.analyzer.add_entity("GPT-4")  # 留下一个实体在缓冲区
        # 使用字典赋值来代替 append
        self.analyzer.unmatched_buffer["孤儿实体X"] = MOCK_ENTITY_EMBEDDINGS[
            "未知实体A"
        ]

        self.analyzer.shutdown()

        # 验证实体缓冲区是否被处理并清空
        self.assertEqual(len(self.analyzer.entity_buffer), 0)
        # 验证 LLMProcessor.get_embeddings 是否被调用
        self.mock_llm_processor.get_embeddings.assert_called_once()
        # 验证数据库调用 (因为 GPT-4 匹配成功)
        self.mock_db.increment_trend_score.assert_called_once()

        # 验证孤儿实体缓冲区是否被处理并清空
        self.assertEqual(len(self.analyzer.unmatched_buffer), 0)
        self.assertTrue(self._original_os_path_exists(UNMATCHED_ENTITIES_PATH))

        # 验证 pickle 文件内容
        with open(UNMATCHED_ENTITIES_PATH, "rb") as f:
            content = pickle.load(f)
            self.assertIn("孤儿实体X", content)
            self.assertEqual(len(content), 1)


if __name__ == "__main__":
    unittest.main()
