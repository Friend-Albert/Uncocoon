# /Users/carpediem/project/Uncocoon/uncocoon/vector_store.py
import time
from typing import Any, List, Optional

import lancedb
import pandas as pd
import pyarrow as pa
from openai import OpenAI

from uncocoon.config import get_config_manager
from uncocoon.logger_config import logger
from uncocoon.metrics import metrics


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
                pa.field("vector", pa.list_(pa.float32(), list_size=self.embedding_dim)),
            ]
        )

        try:
            self.table = self.db.open_table(self.collection_name)
            logger.info(f"向量数据库表已连接: {self.collection_name}")
        except ValueError:
            self.table = self.db.create_table(self.collection_name, schema=self.schema, mode="overwrite")
            logger.info(f"向量数据库表已创建: {self.collection_name}")

        # 为 'summary' 字段创建全文搜索 (FTS) 索引，以支持混合检索
        # create_fts_index 是幂等的，如果索引已存在则不会重复创建
        try:
            self.table.create_fts_index("summary", replace=True)
            logger.info("全文搜索 (FTS) 索引已确认或创建。")
        except Exception as e:
            logger.error(f"创建 FTS 索引时出错: {e}", exc_info=True)
            # 根据场景决定是否需要抛出异常
            raise

    def get_embedding(self, text: str) -> List[float]:
        """
        使用配置的嵌入模型为给定文本生成向量。
        """
        start_ts = time.perf_counter()
        success = False
        try:
            response = self.openai_client.embeddings.create(input=[text], model=self.model_name)
            success = True
            return response.data[0].embedding[: self.embedding_dim]
        except Exception:
            log_message = f"生成文本嵌入时出错: model_name={self.model_name}, text_length={len(text)}"
            logger.error(log_message, exc_info=True)
            raise
        finally:
            duration_ms = (time.perf_counter() - start_ts) * 1000
            metrics.record_vector_store("embedding", duration_ms, success)

    def add_article(self, article_id: int, summary: str):
        """
        将单个文章的摘要向量化并添加到数据库。
        """
        start_ts = time.perf_counter()
        success = False
        try:
            vector = self.get_embedding(summary)
            self.table.add(pd.DataFrame([{"id": article_id, "summary": summary, "vector": vector}]))
            success = True
        except Exception:
            logger.error(f"向LanceDB添加文章向量时出错: article_id={article_id}", exc_info=True)
        finally:
            duration_ms = (time.perf_counter() - start_ts) * 1000
            metrics.record_vector_store("add_article", duration_ms, success)

    def delete_articles(self, ids: List[int]):
        """
        根据文章ID列表，从向量数据库中删除对应的向量。
        """
        start_ts = time.perf_counter()
        success = False
        if not ids:
            logger.info("没有需要删除的向量，操作跳过。")
            metrics.record_vector_store("delete", 0.0, True)
            return

        try:
            # LanceDB的delete方法接受一个SQL-like的where子句
            where_clause = f"id IN ({', '.join(map(str, ids))})"
            self.table.delete(where_clause)
            logger.info(f"已成功从LanceDB中删除 {len(ids)} 个向量。")
            success = True
        except Exception:
            logger.error(f"从LanceDB删除文章向量时出错: ids={ids}", exc_info=True)
        finally:
            duration_ms = (time.perf_counter() - start_ts) * 1000
            metrics.record_vector_store("delete", duration_ms, success)

    def query_similar_articles(self, query_text: str, n_results: int = 5) -> List[int]:
        """
        根据查询文本，检索最相似的文章ID。
        """
        start_ts = time.perf_counter()
        success = False
        try:
            query_vector = self.get_embedding(query_text)
            results = self.table.search(query_vector).metric("cosine").limit(n_results).to_pandas()
            success = True
            return results["id"].astype(int).tolist() if not results.empty else []
        except Exception:
            log_message = f"在LanceDB中查询相似文章时出错: query_length={len(query_text)}, n_results={n_results}"
            logger.error(log_message, exc_info=True)
            return []
        finally:
            duration_ms = (time.perf_counter() - start_ts) * 1000
            metrics.record_vector_store("query", duration_ms, success)

    def add_briefing(self, briefing_data: dict):
        """
        将简报的核心内容向量化并连同元数据存入一个新的LanceDB表。
        """
        briefing_table_name = "briefings"
        try:
            focus_points = briefing_data.get("briefing", {}).get("focus_points", [])
            focus_points_str = "\n".join([f"- {p.get('point', '')}: {p.get('reason', '')}" for p in focus_points])
            content_for_embedding = (
                f"时事简评: {briefing_data.get('briefing', {}).get('review', '')}\n\n未来关注点:\n{focus_points_str}"
            )
            vector = self.get_embedding(content_for_embedding)

            data_to_add = {
                "vector": vector,
                "generation_date": pd.to_datetime(briefing_data["generation_date"]),
                "importance_score": briefing_data["importance_score"],
                "token_usage_prompt": briefing_data["token_usage"]["prompt_tokens"],
                "token_usage_completion": briefing_data["token_usage"]["completion_tokens"],
                "briefing_summary": briefing_data.get("briefing", {}).get("review", ""),
                "briefing_focus": focus_points_str,
            }

            try:
                briefing_table = self.db.open_table(briefing_table_name)
                briefing_table.add([data_to_add])
                logger.info(f"简报已存入LanceDB: {briefing_table_name}")
            except ValueError:
                self.db.create_table(briefing_table_name, [data_to_add], mode="overwrite")
                logger.info(f"简报表已创建并写入数据: {briefing_table_name}")

        except Exception:
            log_message = f"向LanceDB添加简报时出错: {briefing_table_name}"
            logger.error(log_message, exc_info=True)

    def list_all_briefings(
        self,
        sort_by: str = "generation_date",
        ascending: bool = False,
        limit: Optional[int] = None,
    ) -> List[Any]:
        """
        从LanceDB中查询所有已存储的简报，并支持排序和数量限制。
        """
        briefing_table_name = "briefings"
        try:
            briefing_table = self.db.open_table(briefing_table_name)
        except ValueError:
            logger.warning(f"简报表不存在，返回空列表: {briefing_table_name}")
            return []

        try:
            df = briefing_table.to_pandas()
            if df.empty:
                return []

            valid_sort_keys = ["generation_date", "importance_score"]
            if sort_by not in valid_sort_keys:
                log_message = (
                    f"无效的排序字段，使用默认值: requested_sort_by={sort_by}, default_sort_by=generation_date"
                )
                logger.warning(log_message)
                sort_by = "generation_date"

            df_sorted = df.sort_values(by=sort_by, ascending=ascending)

            # 在转换格式前应用 limit
            if limit is not None and limit > 0:
                df_sorted = df_sorted.head(limit)

            df_final = df_sorted.drop(columns=["vector"])

            if "generation_date" in df_final.columns:
                df_final["generation_date"] = pd.to_datetime(df_final["generation_date"]).dt.strftime(
                    "%Y-%m-%d %H:%M:%S"
                )

            return df_final.to_dict("records")
        except Exception:
            log_message = f"查询或处理简报数据时出错: {briefing_table_name}"
            logger.error(log_message, exc_info=True)
            return []
