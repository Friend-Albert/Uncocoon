import time
from typing import Any, List, Optional

import lancedb
import pandas as pd
import pyarrow as pa
from langchain_openai import OpenAIEmbeddings

from uncocoon.config import get_config_manager
from uncocoon.llm.embeddings import BypassTokenEmbeddings
from uncocoon.logger_config import logger
from uncocoon.metrics import metrics


class LangChainVectorStore:
    """
    基于 LangChain 的 LanceDB 适配，实现与旧 VectorStore 相同的接口。
    """

    def __init__(
        self,
        config_manager: Optional[Any] = None,
        embeddings: Optional[OpenAIEmbeddings] = None,
        connection: Optional[Any] = None,
        db_path: Optional[str] = None,
        article_table: Optional[str] = None,
    ):
        if config_manager is None:
            config_manager = get_config_manager()

        db_config = config_manager.get("lancedb", {}) if hasattr(config_manager, "get") else {}
        self.db_path = db_path or db_config.get("path", "./lancedb_db")
        self.article_table = article_table or db_config.get("collection_name", "articles")
        self.briefing_table = "briefings"
        embedding_config = config_manager.get("embedding_model", {}) if hasattr(config_manager, "get") else {}
        self.embedding_dim = embedding_config.get("embedding_dim")

        if embeddings is None:
            api_key = embedding_config.get("api_key")
            base_url = embedding_config.get("base_url")
            model_name = embedding_config.get("model_name")
            if not all([api_key, base_url, model_name]):
                raise ValueError("Embedding 模型配置不完整 (api_key, base_url, model_name)")
            # 默认使用绕过 tiktoken 的实现
            self.embeddings = BypassTokenEmbeddings(config_manager=config_manager)
        else:
            self.embeddings = embeddings

        self.connection = connection or lancedb.connect(self.db_path)
        try:
            self.table = self.connection.open_table(self.article_table)
        except Exception:
            self.table = None

    def add_article(self, article_id: int, summary: str):
        start_ts = time.perf_counter()
        success = False
        try:
            raw_vec = list(self.embeddings.embed_documents([summary])[0])
            vector = self._align_vector(raw_vec)
            table = self._ensure_article_table(len(vector))
            df = pd.DataFrame([{"id": int(article_id), "summary": summary, "vector": vector}])
            table.add(df)
            success = True
        except Exception:
            logger.error(f"LangChain 向量存储写入文章失败: article_id={article_id}", exc_info=True)
        finally:
            duration_ms = (time.perf_counter() - start_ts) * 1000
            metrics.record_vector_store("lc_add_article", duration_ms, success)

    def add_articles_bulk(self, items: List[tuple[int, str]]):
        """批量写入文章向量。items: [(id, summary), ...]"""
        start_ts = time.perf_counter()
        success = False
        if not items:
            metrics.record_vector_store("lc_add_articles_bulk", 0.0, True)
            return
        try:
            summaries = [s for _, s in items]
            ids = [int(i) for i, _ in items]
            raw_vecs = self.embeddings.embed_documents(summaries)
            target_len = self.embedding_dim or (len(raw_vecs[0]) if raw_vecs else 0)
            table = self._ensure_article_table(target_len or len(raw_vecs[0]))
            aligned = [self._align_vector(list(v), target_len=target_len) for v in raw_vecs]
            df = pd.DataFrame({"id": ids, "summary": summaries, "vector": aligned})
            table.add(df)
            success = True
        except Exception:
            logger.error("LangChain 向量存储批量写入失败", exc_info=True)
        finally:
            duration_ms = (time.perf_counter() - start_ts) * 1000
            metrics.record_vector_store("lc_add_articles_bulk", duration_ms, success)

    def delete_articles(self, ids: List[int]):
        start_ts = time.perf_counter()
        success = False
        if not ids:
            metrics.record_vector_store("lc_delete", 0.0, True)
            return
        try:
            table = self.table or self.connection.open_table(self.article_table)
            ids_str = [str(i) for i in ids]
            field = None
            try:
                field = table.schema.field("id")
            except KeyError:
                field = None
            if field and pa.types.is_integer(field.type):
                where = f"id IN ({', '.join(ids_str)})"
            else:
                quoted = ", ".join([f"'{i}'" for i in ids_str])
                where = f"id IN ({quoted})"
            table.delete(where)
            success = True
        except Exception:
            logger.error(f"LangChain 向量存储删除失败: ids={ids}", exc_info=True)
        finally:
            duration_ms = (time.perf_counter() - start_ts) * 1000
            metrics.record_vector_store("lc_delete", duration_ms, success)

    def query_similar_articles(self, query_text: str, n_results: int = 5) -> List[int]:
        start_ts = time.perf_counter()
        success = False
        try:
            raw_vec = list(self.embeddings.embed_query(query_text))
            table = self._ensure_article_table(self._get_table_vector_len() or len(raw_vec))
            vector = self._align_vector(raw_vec, target_len=self._get_table_vector_len())
            results = table.search(vector, vector_column_name="vector").metric("cosine").limit(n_results).to_pandas()
            success = True
            return results["id"].astype(int).tolist() if not results.empty else []
        except Exception:
            logger.error(
                f"LangChain 向量存储查询失败: query_length={len(query_text)}, n_results={n_results}",
                exc_info=True,
            )
            return []
        finally:
            duration_ms = (time.perf_counter() - start_ts) * 1000
            metrics.record_vector_store("lc_query", duration_ms, success)

    def add_briefing(self, briefing_data: dict):
        start_ts = time.perf_counter()
        success = False
        try:
            focus_points = briefing_data.get("briefing", {}).get("focus_points", [])
            focus_points_str = "\n".join([f"- {p.get('point', '')}: {p.get('reason', '')}" for p in focus_points])
            content_for_embedding = (
                f"时事简评: {briefing_data.get('briefing', {}).get('review', '')}\n\n未来关注点:\n{focus_points_str}"
            )

            raw_vec = list(self.embeddings.embed_documents([content_for_embedding])[0])
            vector = self._align_vector(raw_vec)
            table = self._ensure_briefing_table(len(vector))
            data_to_add = {
                "vector": vector,
                "generation_date": briefing_data["generation_date"],
                "importance_score": briefing_data["importance_score"],
                "token_usage_prompt": briefing_data["token_usage"]["prompt_tokens"],
                "token_usage_completion": briefing_data["token_usage"]["completion_tokens"],
                "briefing_summary": briefing_data.get("briefing", {}).get("review", ""),
                "briefing_focus": focus_points_str,
            }

            table.add(pd.DataFrame([data_to_add]))
            success = True
        except Exception:
            logger.error("LangChain 向量存储写入简报失败", exc_info=True)
        finally:
            duration_ms = (time.perf_counter() - start_ts) * 1000
            metrics.record_vector_store("lc_add_briefing", duration_ms, success)

    def list_all_briefings(
        self, sort_by: str = "generation_date", ascending: bool = False, limit: Optional[int] = None
    ) -> List[Any]:
        try:
            table = self.connection.open_table(self.briefing_table)
        except Exception:
            logger.warning("LangChain 简报表不存在，返回空列表。")
            return []

        try:
            df = table.to_pandas()
            if df.empty:
                return []
            valid_sort_keys = ["generation_date", "importance_score"]
            if sort_by not in valid_sort_keys or sort_by not in df.columns:
                sort_by = None

            if "vector" in df.columns:
                df = df.drop(columns=["vector"])

            if sort_by:
                df = df.sort_values(by=sort_by, ascending=ascending)
            if limit is not None and limit > 0:
                df = df.head(limit)

            if "generation_date" in df.columns:
                df["generation_date"] = pd.to_datetime(df["generation_date"]).dt.strftime("%Y-%m-%d %H:%M:%S")
            return df.to_dict("records")
        except Exception:
            logger.error("LangChain 简报列表查询失败", exc_info=True)
            return []

    def _ensure_article_table(self, vector_len: int):
        if self.table:
            self.table = self._validate_or_recreate_article_table(self.table, vector_len)
            return self.table
        try:
            table = self.connection.open_table(self.article_table)
            self.table = self._validate_or_recreate_article_table(table, vector_len)
            return self.table
        except Exception:
            pass

        self.table = self._create_article_table(vector_len)
        return self.table

    def _ensure_briefing_table(self, vector_len: int):
        try:
            table = self.connection.open_table(self.briefing_table)
            return self._validate_or_recreate_briefing_table(table, vector_len)
        except Exception:
            pass

        return self._create_briefing_table(vector_len)

    def _validate_or_recreate_article_table(self, table, expected_len: int):
        if "vector" not in table.schema.names:
            return self._create_article_table(expected_len)

        vec_field = table.schema.field("vector")
        current_len = getattr(vec_field.type, "list_size", None)
        if current_len and current_len != expected_len:
            return self._create_article_table(expected_len)
        return table

    def _validate_or_recreate_briefing_table(self, table, expected_len: int):
        if "vector" not in table.schema.names:
            return self._create_briefing_table(expected_len)
        vec_field = table.schema.field("vector")
        current_len = getattr(vec_field.type, "list_size", None)
        if current_len and current_len != expected_len:
            return self._create_briefing_table(expected_len)
        return table

    def _create_article_table(self, vector_len: int):
        schema = pa.schema(
            [
                pa.field("id", pa.int64()),
                pa.field("summary", pa.string()),
                pa.field("vector", pa.list_(pa.float32(), list_size=vector_len)),
            ]
        )
        return self.connection.create_table(self.article_table, schema=schema, mode="overwrite")

    def _create_briefing_table(self, vector_len: int):
        schema = pa.schema(
            [
                pa.field("vector", pa.list_(pa.float32(), list_size=vector_len)),
                pa.field("generation_date", pa.string()),
                pa.field("importance_score", pa.int64()),
                pa.field("token_usage_prompt", pa.int64()),
                pa.field("token_usage_completion", pa.int64()),
                pa.field("briefing_summary", pa.string()),
                pa.field("briefing_focus", pa.string()),
            ]
        )
        return self.connection.create_table(self.briefing_table, schema=schema, mode="overwrite")

    def _align_vector(self, vec: List[float], target_len: Optional[int] = None) -> List[float]:
        target = target_len or self.embedding_dim or len(vec)
        if len(vec) > target:
            return vec[:target]
        if len(vec) < target:
            return vec + [0.0] * (target - len(vec))
        return vec

    def _get_table_vector_len(self) -> Optional[int]:
        if not self.table:
            return None
        try:
            field = self.table.schema.field("vector")
            return getattr(field.type, "list_size", None)
        except Exception:
            return None
