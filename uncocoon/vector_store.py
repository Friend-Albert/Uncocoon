# /Users/carpediem/project/Uncocoon/uncocoon/vector_store.py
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
        """
        if config_manager is None:
            config_manager = get_config_manager()

        db_config = config_manager.get("lancedb", {})
        self.db_path = db_config.get("path", "./lancedb_db")
        self.collection_name = db_config.get("collection_name", "articles")

        embedding_config = config_manager.get("embedding_model", {})
        api_key = embedding_config.get("api_key")
        base_url = embedding_config.get("base_url")
        self.model_name = embedding_config.get("model_name")
        self.embedding_dim = embedding_config.get("embedding_dim")

        if not all([api_key, base_url, self.model_name, self.embedding_dim]):
            raise ValueError("Embedding model配置不完整 (api_key, base_url, name, dim)")

        self.openai_client = OpenAI(api_key=api_key, base_url=base_url)
        self.db = lancedb.connect(self.db_path)

        self.schema = pa.schema(
            [
                pa.field("id", pa.int64()),
                pa.field("summary", pa.string()),
                pa.field(
                    "vector", pa.list_(pa.float32(), list_size=self.embedding_dim)
                ),
            ]
        )

        try:
            self.table = self.db.open_table(self.collection_name)
            logger.info(
                "向量数据库表已连接", table_name=self.collection_name, action="opened"
            )
        except ValueError:
            self.table = self.db.create_table(
                self.collection_name, schema=self.schema, mode="overwrite"
            )
            logger.info(
                "向量数据库表已创建", table_name=self.collection_name, action="created"
            )

    def get_embedding(self, text: str) -> List[float]:
        """
        使用配置的嵌入模型为给定文本生成向量。
        """
        try:
            response = self.openai_client.embeddings.create(
                input=[text], model=self.model_name
            )
            return response.data[0].embedding[: self.embedding_dim]
        except Exception:
            logger.error(
                "生成文本嵌入时出错",
                model_name=self.model_name,
                text_length=len(text),
                exc_info=True,
            )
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
        except Exception:
            logger.error(
                "向LanceDB添加文章向量时出错", article_id=article_id, exc_info=True
            )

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
            return results["id"].astype(int).tolist() if not results.empty else []
        except Exception:
            logger.error(
                "在LanceDB中查询相似文章时出错",
                query_length=len(query_text),
                n_results=n_results,
                exc_info=True,
            )
            return []

    def add_briefing(self, briefing_data: dict):
        """
        将简报的核心内容向量化并连同元数据存入一个新的LanceDB表。
        """
        briefing_table_name = "briefings"
        try:
            focus_points = briefing_data.get("briefing", {}).get("focus_points", [])
            focus_points_str = "\n".join(
                [f"- {p.get('point', '')}: {p.get('reason', '')}" for p in focus_points]
            )
            content_for_embedding = (
                f"时事简评: {briefing_data.get('briefing', {}).get('review', '')}\n\n"
                f"未来关注点:\n{focus_points_str}"
            )
            vector = self.get_embedding(content_for_embedding)

            data_to_add = {
                "vector": vector,
                "generation_date": pd.to_datetime(briefing_data["generation_date"]),
                "importance_score": briefing_data["importance_score"],
                "token_usage_prompt": briefing_data["token_usage"]["prompt_tokens"],
                "token_usage_completion": briefing_data["token_usage"][
                    "completion_tokens"
                ],
                "briefing_summary": briefing_data.get("briefing", {}).get("review", ""),
                "briefing_focus": focus_points_str,
            }

            try:
                briefing_table = self.db.open_table(briefing_table_name)
                briefing_table.add([data_to_add])
                logger.info(
                    "简报已存入LanceDB", table_name=briefing_table_name, action="added"
                )
            except ValueError:
                self.db.create_table(
                    briefing_table_name, [data_to_add], mode="overwrite"
                )
                logger.info(
                    "简报表已创建并写入数据",
                    table_name=briefing_table_name,
                    action="created",
                )

        except Exception:
            logger.error(
                "向LanceDB添加简报时出错", table_name=briefing_table_name, exc_info=True
            )

    def list_all_briefings(
        self, sort_by: str = "generation_date", ascending: bool = False
    ) -> List[Any]:
        """
        从LanceDB中查询所有已存储的简报，并支持排序。
        """
        briefing_table_name = "briefings"
        try:
            briefing_table = self.db.open_table(briefing_table_name)
        except ValueError:
            logger.warning("简报表不存在，返回空列表", table_name=briefing_table_name)
            return []

        try:
            df = briefing_table.to_pandas()
            if df.empty:
                return []

            valid_sort_keys = ["generation_date", "importance_score"]
            if sort_by not in valid_sort_keys:
                logger.warning(
                    "无效的排序字段，使用默认值",
                    requested_sort_by=sort_by,
                    default_sort_by="generation_date",
                )
                sort_by = "generation_date"

            df_sorted = df.sort_values(by=sort_by, ascending=ascending).drop(
                columns=["vector"]
            )

            if "generation_date" in df_sorted.columns:
                df_sorted["generation_date"] = pd.to_datetime(
                    df_sorted["generation_date"]
                ).dt.strftime("%Y-%m-%d %H:%M:%S")

            return df_sorted.to_dict("records")
        except Exception:
            logger.error(
                "查询或处理简报数据时出错",
                table_name=briefing_table_name,
                exc_info=True,
            )
            return []
