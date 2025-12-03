import time
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Sequence

import lancedb
import pandas as pd
import pyarrow as pa

from uncocoon.config import get_config_manager
from uncocoon.llm.embeddings import BypassTokenEmbeddings
from uncocoon.logger_config import logger


class MemoryStore:
    """
    分级记忆存储：
    - 单表 + level 字段
    - TTL 由 expires_at 控制，清理时删除过期/已提升的记录
    """

    def __init__(
        self,
        config_manager: Optional[Any] = None,
        embeddings: Optional[Any] = None,
        connection: Optional[Any] = None,
        table_name: str = "memory_entries",
        embedding_dim: Optional[int] = None,
    ):
        if config_manager is None:
            config_manager = get_config_manager()

        db_config = config_manager.get("lancedb", {}) if hasattr(config_manager, "get") else {}
        self.db_path = db_config.get("path", "./lancedb_db")
        self.table_name = table_name

        embedding_config = config_manager.get("embedding_model", {}) if hasattr(config_manager, "get") else {}
        self.embedding_dim = embedding_dim or embedding_config.get("embedding_dim")

        if embeddings is None:
            self.embeddings = BypassTokenEmbeddings(config_manager=config_manager)
        else:
            self.embeddings = embeddings

        self.connection = connection or lancedb.connect(self.db_path)
        try:
            self.table = self.connection.open_table(self.table_name)
        except Exception:
            self.table = None

    # --- public apis ---
    def add_entry(
        self,
        level: str,
        content: str,
        tags: Optional[Sequence[str]] = None,
        ttl_days: int = 3,
    ) -> int:
        """新增记忆条目，返回生成的 id。"""
        start = time.time()
        entry_id = int(start * 1000)
        expires = datetime.now(timezone.utc) + timedelta(days=ttl_days)
        vector_raw = list(self.embeddings.embed_documents([content])[0])
        vector = self._align_vector(vector_raw)
        table = self._ensure_table(len(vector))
        df = pd.DataFrame(
            [
                {
                    "id": entry_id,
                    "level": level,
                    "content": content,
                    "vector": vector,
                    "tags": list(tags) if tags else [],
                    "created_at": datetime.now(timezone.utc).isoformat(),
                    "expires_at": expires.isoformat(),
                }
            ]
        )
        table.add(df)
        logger.info("memory: add_entry level=%s id=%s content=%s", level, entry_id, content)
        return entry_id

    def search(
        self,
        query_text: str,
        levels: Sequence[str],
        k: int = 5,
        not_before: Optional[datetime] = None,
    ) -> List[Dict[str, Any]]:
        """按层级查询相似记忆，返回原始记录字典。"""
        vector_raw = list(self.embeddings.embed_query(query_text))
        table = self._ensure_table(len(vector_raw))
        vector = self._align_vector(vector_raw, target_len=self.embedding_dim or len(vector_raw))
        level_clause = ", ".join([f"'{lvl}'" for lvl in levels])
        now_iso = datetime.now(timezone.utc).isoformat()
        where = f"level IN ({level_clause}) AND expires_at >= '{now_iso}'"
        if not_before:
            where += f" AND created_at >= '{not_before.isoformat()}'"
        try:
            df = table.search(vector, vector_column_name="vector").where(where).metric("cosine").limit(k).to_pandas()
            return df.to_dict("records") if not df.empty else []
        except Exception:
            logger.error("MemoryStore 检索失败", exc_info=True)
            return []

    def get_active_entries(self, levels: Optional[Sequence[str]] = None) -> List[Dict[str, Any]]:
        """获取未过期的记录，可按层级过滤。"""
        now_iso = datetime.now(timezone.utc).isoformat()
        try:
            table = self._ensure_table(self._get_vector_len() or (self.embedding_dim or 0) or 1)
            df = table.to_pandas()
            if df.empty:
                return []
            df = df[df["expires_at"] >= now_iso]
            if levels:
                df = df[df["level"].isin(levels)]
            return df.to_dict("records") if not df.empty else []
        except Exception:
            logger.error("MemoryStore 获取活动记录失败", exc_info=True)
            return []

    def delete_entries(self, ids: Sequence[int]):
        """根据 id 删除记录。"""
        if not ids:
            return
        try:
            table = self._ensure_table(self._get_vector_len() or (self.embedding_dim or 0) or 1)
            ids_str = ", ".join([str(i) for i in ids])
            table.delete(where=f"id IN ({ids_str})")
        except Exception:
            logger.error("MemoryStore 删除记录失败", exc_info=True)

    def cleanup_expired(self):
        """清理过期记录。"""
        now_iso = datetime.now(timezone.utc).isoformat()
        try:
            table = self._ensure_table(self._get_vector_len() or (self.embedding_dim or 0) or 1)
            table.delete(where=f"expires_at < '{now_iso}'")
        except Exception:
            logger.error("MemoryStore 清理过期记录失败", exc_info=True)

    # --- internal ---
    def _align_vector(self, vec: List[float], target_len: Optional[int] = None) -> List[float]:
        target_len = target_len or self.embedding_dim or len(vec)
        if len(vec) == target_len:
            return vec
        if len(vec) > target_len:
            return vec[:target_len]
        padded = vec + [0.0] * (target_len - len(vec))
        return padded

    def _get_vector_len(self) -> Optional[int]:
        try:
            table = self.connection.open_table(self.table_name)
            vec_field = table.schema.field("vector")
            return getattr(vec_field.type, "list_size", None)
        except Exception:
            return None

    def _ensure_table(self, vector_len: int):
        if self.table:
            self.table = self._validate_or_recreate_table(self.table, vector_len)
            return self.table
        try:
            table = self.connection.open_table(self.table_name)
            self.table = self._validate_or_recreate_table(table, vector_len)
            return self.table
        except Exception:
            pass
        self.table = self._create_table(vector_len)
        return self.table

    def _validate_or_recreate_table(self, table, expected_len: int):
        if "vector" not in table.schema.names:
            return self._create_table(expected_len)
        vec_field = table.schema.field("vector")
        current_len = getattr(vec_field.type, "list_size", None)
        if current_len and current_len != expected_len:
            return self._create_table(expected_len)
        return table

    def _create_table(self, vector_len: int):
        schema = pa.schema(
            [
                pa.field("id", pa.int64()),
                pa.field("level", pa.string()),
                pa.field("content", pa.string()),
                pa.field("vector", pa.list_(pa.float32(), list_size=vector_len)),
                pa.field("tags", pa.list_(pa.string())),
                pa.field("created_at", pa.string()),
                pa.field("expires_at", pa.string()),
            ]
        )
        return self.connection.create_table(self.table_name, schema=schema, mode="overwrite")
