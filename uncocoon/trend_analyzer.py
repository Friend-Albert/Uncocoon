# uncocoon/trend_analyzer.py

import os
import pickle
from typing import Dict, List, Tuple

import numpy as np

from uncocoon.database import Database
from uncocoon.llm_processor import LLMProcessor
from uncocoon.logger_config import logger

# --- 核心常量 ---
# 批处理大小：当待处理实体达到此数量时，触发一次统一计算
BATCH_SIZE = 30
# 相似度阈值：实体与行业的余弦相似度得分高于此值才被视为有效匹配
SIMILARITY_THRESHOLD = 0.7
# 孤儿实体缓冲区大小：当未匹配实体达到此数量时，触发一次文件写入
UNMATCHED_FLUSH_SIZE = 10

# 定义文件路径
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
EMBEDDINGS_PATH = os.path.join(BASE_DIR, "..", "data", "industry_embeddings.pkl")
UNMATCHED_ENTITIES_PATH = os.path.join(BASE_DIR, "..", "data", "orphan_embeddings.pkl")


class TrendAnalyzer:
    """
    趋势分析器。
    负责将从文章中提取的实体与预定义的行业分类进行语义匹配，并为行业累加热度分数。
    它采用批处理机制以提升效率，并能捕获无法匹配任何已知行业的“孤儿”实体，以备未来发现新趋势。
    """

    def __init__(self, db: Database):
        """
        初始化趋势分析器。
        1. 加载预计算好的行业嵌入基准。
        2. 初始化LLM处理器，用于计算新实体的嵌入。
        3. 初始化实体缓冲区和孤儿实体缓冲区。
        4. 接收一个数据库实例用于持久化分数。
        """
        logger.info("初始化趋势分析器 (TrendAnalyzer)...")
        self.db = db
        self.industry_embeddings = self._load_industry_embeddings()
        self.llm_processor = LLMProcessor()

        # 核心缓冲区
        self.entity_buffer: List[str] = []
        self.unmatched_buffer: Dict[str, np.ndarray] = {}

        logger.info(
            f"趋势分析器初始化完成。已加载 {len(self.industry_embeddings)} 个行业基准。"
        )

    def _load_industry_embeddings(self) -> Dict[str, List[float]]:
        """从pickle文件中加载行业嵌入基准。"""
        try:
            with open(EMBEDDINGS_PATH, "rb") as f:
                return pickle.load(f)
        except FileNotFoundError:
            logger.error(f"行业嵌入基准文件未找到: {EMBEDDINGS_PATH}")
            raise
        except Exception as e:
            logger.error(f"加载行业嵌入基准文件时出错: {e}")
            raise

    def save_industry_vectors(self, industry_vectors: Dict[str, np.ndarray]):
        """
        将更新后的行业向量字典保存到 pickle 文件。

        Args:
            industry_vectors (Dict[str, np.ndarray]): 最新的行业向量字典。
        """
        try:
            with open(EMBEDDINGS_PATH, "wb") as f:
                pickle.dump(industry_vectors, f)
            logger.info(
                f"已成功将 {len(industry_vectors)} 个行业向量保存到 {EMBEDDINGS_PATH}"
            )
        except IOError as e:
            logger.error(f"保存行业向量文件时出错: {e}")

    def add_entity(self, entity_text: str):
        """
        添加一个待分析的实体。
        当缓冲区满时，会自动触发批处理。
        """
        self.entity_buffer.append(entity_text)
        if len(self.entity_buffer) >= BATCH_SIZE:
            logger.info(f"实体缓冲区已满 ({BATCH_SIZE}个)，开始批处理...")
            self._process_batch()

    def _process_batch(self):
        """
        对缓冲区中的实体进行批处理。
        1. 为所有实体获取嵌入向量。
        2. 对每个实体，计算与所有行业的相似度。
        3. 根据阈值进行匹配、计分或存入孤儿缓冲区。
        4. 清空实体缓冲区。
        """
        if not self.entity_buffer:
            return

        try:
            # 步骤1: 批量获取嵌入
            entity_embeddings = self.llm_processor.get_embeddings(self.entity_buffer)

            # 步骤2 & 3: 匹配与计分
            first_match_scores = []
            third_match_scores = []

            entity_pairs = zip(self.entity_buffer, entity_embeddings)
            for entity_text, entity_embedding in entity_pairs:
                # 获取所有行业与实体的相似度，并排序
                all_similarities = []
                entity_vec = np.array(entity_embedding)
                entity_norm = np.linalg.norm(entity_vec)

                if entity_norm == 0:
                    # 如果实体向量为零，则无法计算相似度，视为孤儿实体
                    self.unmatched_buffer[entity_text] = np.array(entity_embedding)
                    continue

                industry_items = self.industry_embeddings.items()
                for industry_name, industry_embedding_val in industry_items:
                    industry_vec = np.array(industry_embedding_val)
                    industry_norm = np.linalg.norm(industry_vec)

                    if industry_norm == 0:
                        continue

                    similarity = np.dot(entity_vec, industry_vec) / (
                        entity_norm * industry_norm
                    )
                    all_similarities.append((industry_name, similarity))

                # 按相似度降序排序
                all_similarities.sort(key=lambda x: x[1], reverse=True)

                # 记录第一匹配和第三匹配的分数
                if len(all_similarities) >= 1:
                    first_match_scores.append(all_similarities[0][1])
                if len(all_similarities) >= 3:
                    third_match_scores.append(all_similarities[2][1])

                # 根据阈值进行匹配和计分
                matched_industries = [
                    item for item in all_similarities if item[1] >= SIMILARITY_THRESHOLD
                ]

                if matched_industries:
                    for industry_name, score in matched_industries:
                        self.db.increment_trend_score(industry_name, score)
                        logger.debug(
                            f"实体 '{entity_text}' 匹配到行业 '{industry_name}' "
                            f"(得分: {score:.4f})，分数已更新。"
                        )
                else:
                    # 如果没有匹配到任何行业，则视为孤儿实体
                    logger.debug(
                        f"实体 '{entity_text}' 未能匹配任何行业，存入孤儿缓冲区。"
                    )
                    self.unmatched_buffer[entity_text] = np.array(entity_embedding)

            # 统计并记录均值和方差
            if first_match_scores and third_match_scores:
                logger.info(
                    f"批次统计 - 1st:{np.mean(first_match_scores):.4f} "
                    f"3rd:{np.mean(third_match_scores):.4f}"
                )

            # 检查是否需要清空孤儿实体缓冲区
            if len(self.unmatched_buffer) >= UNMATCHED_FLUSH_SIZE:
                self._flush_unmatched_buffer()

        except Exception as e:
            logger.error(f"实体批处理过程中发生错误: {e}", exc_info=True)
        finally:
            # 步骤4: 清空缓冲区
            self.entity_buffer.clear()
            logger.info("实体批处理完成，缓冲区已清空。")

    def _find_best_match(
        self, entity_embedding: List[float]
    ) -> List[Tuple[str, float]]:
        """
        计算给定实体嵌入与所有行业基准的匹配。
        返回: 一个列表，包含所有相似度超过阈值的 (行业名, 相似度得分) 元组。
        """
        # 使用Numpy进行高效的向量运算
        entity_vec = np.array(entity_embedding)
        entity_norm = np.linalg.norm(entity_vec)

        if entity_norm == 0:
            return []

        matched_industries: List[Tuple[str, float]] = []

        for industry_name, industry_embedding_val in self.industry_embeddings.items():
            industry_vec = np.array(industry_embedding_val)
            industry_norm = np.linalg.norm(industry_vec)

            if industry_norm == 0:
                continue

            # 计算余弦相似度
            similarity = np.dot(entity_vec, industry_vec) / (
                entity_norm * industry_norm
            )

            if similarity >= SIMILARITY_THRESHOLD:
                matched_industries.append((industry_name, similarity))

        return matched_industries

    def _flush_unmatched_buffer(self):
        """将孤儿实体缓冲区的内容合并到二进制文件中。"""
        if not self.unmatched_buffer:
            return

        logger.info(
            f"孤儿实体缓冲区已满 ({len(self.unmatched_buffer)}个)，"
            f"开始写入二进制文件..."
        )

        # 1. 读取现有数据（如果文件存在）
        try:
            if os.path.exists(UNMATCHED_ENTITIES_PATH):
                with open(UNMATCHED_ENTITIES_PATH, "rb") as f:
                    existing_data = pickle.load(f)
            else:
                existing_data = {}
        except (IOError, pickle.UnpicklingError) as e:
            logger.warning(f"读取孤儿实体文件失败，将创建一个新文件: {e}")
            existing_data = {}

        # 2. 合并新数据
        existing_data.update(self.unmatched_buffer)

        # 3. 写回完整数据
        try:
            with open(UNMATCHED_ENTITIES_PATH, "wb") as f:
                pickle.dump(existing_data, f)
            logger.info(
                f"成功将 {len(self.unmatched_buffer)} 个新孤儿实体写入到 "
                f"{UNMATCHED_ENTITIES_PATH}。文件现在总共包含 "
                f"{len(existing_data)} 个实体。"
            )
        except IOError as e:
            logger.error(f"写入孤儿实体文件时发生IO错误: {e}")
        finally:
            self.unmatched_buffer.clear()

    def shutdown(self):
        """
        优雅关闭分析器，确保所有缓冲区的数据都被处理。
        """
        logger.info("正在关闭趋势分析器...")
        if self.entity_buffer:
            logger.info("处理剩余的实体...")
            self._process_batch()
        if self.unmatched_buffer:
            logger.info("写入剩余的孤儿实体...")
            self._flush_unmatched_buffer()
        logger.info("趋势分析器已成功关闭。")
