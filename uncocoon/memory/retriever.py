from typing import List, Sequence

from langchain_core.documents import Document
from langchain_core.retrievers import BaseRetriever
from pydantic import PrivateAttr

from uncocoon.memory.store import MemoryStore


class MemoryRetriever(BaseRetriever):
    """基于 MemoryStore 的简单检索器，支持按层级查询。"""

    levels: List[str]
    k: int = 5
    _store: MemoryStore = PrivateAttr()

    def __init__(self, store: MemoryStore, levels: Sequence[str], k: int = 5):
        super().__init__(levels=list(levels), k=k)
        self._store = store

    def _get_relevant_documents(self, query: str, *, run_manager=None) -> List[Document]:
        records = self._store.search(query_text=query, levels=self.levels, k=self.k)
        docs: List[Document] = []
        for item in records:
            docs.append(
                Document(
                    page_content=item.get("content", ""),
                    metadata={
                        "layer": item.get("level"),
                        "created_at": item.get("created_at"),
                        "expires_at": item.get("expires_at"),
                        "id": item.get("id"),
                        "tags": item.get("tags", []),
                    },
                )
            )
        return docs

    def get_relevant_documents(self, query: str) -> List[Document]:
        return self._get_relevant_documents(query)

    async def aget_relevant_documents(self, query: str) -> List[Document]:
        return self._get_relevant_documents(query)
