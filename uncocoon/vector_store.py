# /Users/carpediem/project/Uncocoon/smartbrief/vector_store.py
from typing import Any, List, Optional

import lancedb
import pandas as pd
import pyarrow as pa
from openai import OpenAI

from uncocoon.config import get_config_manager
from uncocoon.logger_config import logger


class VectorStore:
    """
    负责所有与向量数据库 (LanceDB) 的交互。

    该类封装了向量的创建、存储和检索，为RAG功能提供核心支持。
    """

    def __init__(self, config_manager: Optional[Any] = None):
        """
        初始化 VectorStore 实例，并从配置文件正确加载所有API参数。

        Args:
            config_manager (Optional[Any]): 配置管理器实例。
                如果为 None，则会获取全局实例。主要用于测试中的依赖注入。
        """
        # 如果没有提供 config_manager，则获取全局实例
        if config_manager is None:
            config_manager = get_config_manager()

        # --- LanceDB 配置 ---
        db_config = config_manager.get("lancedb", {})
        self.db_path = db_config.get("path", "./lancedb_db")
        self.collection_name = db_config.get("collection_name", "articles")

        # --- Embedding API 配置 ---
        embedding_config = config_manager.get("embedding_model", {})
        api_key = embedding_config.get("api_key")
        base_url = embedding_config.get("base_url")
        self.model_name = embedding_config.get("model_name")
        self.embedding_dim = embedding_config.get("embedding_dim")

        # 检查关键配置是否存在
        if not api_key or not base_url or not self.model_name or not self.embedding_dim:
            raise ValueError(
                "Embedding model配置不完整 (api_key, base_url, "
                "model_name, embedding_dim)。"
            )

        # 初始化 OpenAI 客户端
        self.openai_client = OpenAI(api_key=api_key, base_url=base_url)

        # 初始化LanceDB客户端
        self.db = lancedb.connect(self.db_path)

        # 使用 PyArrow 定义数据模式
        self.schema = pa.schema(
            [
                pa.field("id", pa.int64()),
                pa.field("summary", pa.string()),
                pa.field(
                    "vector", pa.list_(pa.float32(), list_size=self.embedding_dim)
                ),
            ]
        )

        # 获取或创建表
        try:
            self.table = self.db.open_table(self.collection_name)
            logger.info(f"向量数据库已连接，并成功打开表 '{self.collection_name}'。")
        except ValueError:
            self.table = self.db.create_table(
                self.collection_name, schema=self.schema, mode="overwrite"
            )
            logger.info(f"向量数据库已连接，并成功创建表 '{self.collection_name}'。")

    def get_embedding(self, text: str) -> List[float]:
        """
        使用配置的嵌入模型为给定文本生成向量，并根据配置进行降维。
        """
        try:
            response = self.openai_client.embeddings.create(
                input=[text], model=self.model_name
            )
            full_embedding = response.data[0].embedding
            # 降维：截取前 embedding_dim 个维度
            return full_embedding[: self.embedding_dim]
        except Exception as e:
            logger.error(f"生成文本嵌入时出错: {e}")
            raise

    def add_article(self, article_id: int, summary: str):
        """
        将单个文章的摘要向量化并添加到数据库。
        """
        try:
            vector = self.get_embedding(summary)
            self.table.add(
                pd.DataFrame([{"id": article_id, "summary": summary, "vector": vector}])
            )
            logger.debug(f"已将文章 ID {article_id} 的向量添加到LanceDB。")
        except Exception as e:
            logger.error(f"向LanceDB添加文章向量时出错: {e}")

    def query_similar_articles(self, query_text: str, n_results: int = 5) -> List[int]:
        """
        根据查询文本，检索最相似的文章ID。
        """
        try:
            query_vector = self.get_embedding(query_text)

            results = (
                self.table.search(query_vector)
                .metric("cosine")
                .limit(n_results)
                .to_pandas()
            )

            if not results.empty:
                article_ids = results["id"].astype(int).tolist()
                return article_ids
            return []
        except Exception as e:
            logger.error(f"在LanceDB中查询相似文章时出错: {e}")
            return []

    def add_briefing(self, briefing_data: dict):
        """
        将简报的核心内容向量化并连同元数据存入一个新的LanceDB表。
        """
        try:
            briefing_table_name = "briefings"

            # 组合核心内容用于向量化
            focus_points_str = "\n".join(
                [
                    f"- {p.get('point', '')}: {p.get('reason', '')}"
                    for p in briefing_data["briefing"].get("focus_points", [])
                ]
            )
            content_for_embedding = (
                f"时事简评: {briefing_data['briefing']['review']}\n\n"
                f"未来关注点:\n{focus_points_str}"
            )

            # 生成向量
            vector = self.get_embedding(content_for_embedding)

            # 准备要插入的数据
            data_to_add = {
                "vector": vector,
                "generation_date": pd.to_datetime(briefing_data["generation_date"]),
                "importance_score": briefing_data["importance_score"],
                "token_usage_prompt": briefing_data["token_usage"]["prompt_tokens"],
                "token_usage_completion": briefing_data["token_usage"][
                    "completion_tokens"
                ],
                "briefing_summary": briefing_data["briefing"]["review"],
                "briefing_focus": focus_points_str,
            }

            # 获取或创建简报表
            try:
                briefing_table = self.db.open_table(briefing_table_name)
                briefing_table.add([data_to_add])
            except ValueError:
                # 定义一个灵活的schema，因为我们不知道所有字段的类型
                self.db.create_table(
                    briefing_table_name, [data_to_add], mode="overwrite"
                )
                logger.info(
                    f"成功创建新的LanceDB表并写入初始数据: '{briefing_table_name}'"
                )

            logger.info(f"简报已成功存入LanceDB表 '{briefing_table_name}'。")

        except Exception as e:
            logger.error(f"向LanceDB添加简报时出错: {e}", exc_info=True)

    def list_all_briefings(
        self, sort_by: str = "generation_date", ascending: bool = False
    ) -> List[Any]:
        """
        从LanceDB中查询所有已存储的简报，并支持排序。

        Args:
            sort_by (str): 用于排序的字段名 ('generation_date' 或 'importance_score')。
            ascending (bool): 是否按升序排序。

        Returns:
            List[Dict[str, Any]]: 简报数据列表。
        """
        briefing_table_name = "briefings"
        try:
            briefing_table = self.db.open_table(briefing_table_name)
        except ValueError:
            logger.warning(f"简报表 '{briefing_table_name}' 不存在，返回空列表。")
            return []

        try:
            # 获取所有数据
            df = briefing_table.to_pandas()

            if df.empty:
                return []

            # 验证排序字段
            valid_sort_keys = ["generation_date", "importance_score"]
            if sort_by not in valid_sort_keys:
                logger.warning(
                    f"排序字段 '{sort_by}' 无效，将使用默认排序 'generation_date'。"
                )
                sort_by = "generation_date"

            # 排序
            df_sorted = df.sort_values(by=sort_by, ascending=ascending)

            # 移除向量列，因为它对前端无用且数据量大
            df_sorted = df_sorted.drop(columns=["vector"])

            # 将 'generation_date' 转换为 ISO 格式的字符串以便JSON序列化
            if "generation_date" in df_sorted.columns:
                # 确保它是datetime类型，然后再转换
                df_sorted["generation_date"] = pd.to_datetime(
                    df_sorted["generation_date"]
                ).dt.strftime("%Y-%m-%d %H:%M:%S")

            return df_sorted.to_dict("records")

        except Exception as e:
            logger.error(f"查询或处理简报数据时出错: {e}", exc_info=True)
            return []
