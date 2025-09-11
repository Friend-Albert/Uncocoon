import json

import jieba
from rank_bm25 import BM25Okapi
from sentence_transformers import CrossEncoder

from uncocoon.config import get_config_manager
from uncocoon.logger_config import logger
from uncocoon.storage.database import Database
from uncocoon.storage.vector_store import VectorStore


class HybridRetriever:
    """
    封装了混合检索与重排的逻辑。
    """

    def __init__(self, vector_store: VectorStore):
        """
        初始化检索器，并根据配置加载重排模型。
        Args:
            vector_store: 一个已经初始化好的VectorStore对象。
        """
        self.config = get_config_manager()
        self.vector_store = vector_store
        self.table = vector_store.table  # 依然可以保留对table的直接访问，用于后续操作
        logger.info(f"混合检索器已初始化，使用表: '{self.table.name}'")

        self.bm25_index = None
        self.documents_map = {}  # 用于通过ID快速查找文档
        self._build_bm25_index()

        # 根据配置加载重排模型
        self.reranker = None
        self.use_reranker = self.config.get("retriever.reranker.enabled", False)
        if self.use_reranker:
            model_name = self.config.get("retriever.reranker.model", "ms-marco-MiniLM-L-6-v2")
            try:
                logger.info(f"正在加载重排模型: {model_name}...")
                self.reranker = CrossEncoder(model_name)
                logger.info("重排模型加载成功。")
            except Exception as e:
                logger.error(f"加载重排模型失败: {e}")
                self.reranker = None
                self.use_reranker = False

    def _build_bm25_index(self, field: str = "summary"):
        """
        从数据库加载所有文档，并构建BM25关键词索引。
        """
        db = Database(self.config)
        documents = db.get_all_articles_for_indexing()
        db.close()

        if not documents:
            logger.warning("数据库中没有文档，无法构建BM25索引。")
            return

        logger.info(f"开始为 {len(documents)} 个文档构建BM25索引...")
        tokenized_corpus = [list(jieba.cut_for_search(doc[field])) for doc in documents if doc.get(field)]
        self.doc_ids_for_bm25 = [doc["article_id"] for doc in documents if doc.get(field)]

        for doc in documents:
            self.documents_map[doc["article_id"]] = doc

        self.bm25_index = BM25Okapi(tokenized_corpus)
        logger.info("BM25索引构建完成。")

    def search(self, query: str, k: int = 10, rerank_k: int = 5) -> list[dict[str, any]]:
        """
        执行混合检索，并根据配置进行重排。

        Args:
            query: 查询字符串。
            k: 混合检索希望召回的结果数量。
            rerank_k: 如果启用重排，最终返回的顶尖结果数量。

        Returns:
            一个包含最终结果的文档列表。
        """
        if not self.bm25_index:
            logger.error("BM25索引未构建，无法执行关键词检索。")
            return []

        logger.info(f"开始对查询进行混合检索: '{query}'")

        # 1. 向量检索
        vector_search_output = self.vector_store.query_similar_articles(query_text=query, n_results=k * 2)
        logger.debug(
            "[DIAGNOSTIC] Vector store output: %s",
            json.dumps(vector_search_output, ensure_ascii=False, default=str),
        )

        # 从向量检索返回的字典列表中，安全地提取出 article_id
        vector_article_ids = []
        for result in vector_search_output:
            if article_id := result.get("article_id"):
                vector_article_ids.append(article_id)
        vector_results = [
            self.documents_map[article_id] for article_id in vector_article_ids if article_id in self.documents_map
        ]
        logger.info(f"向量检索召回 {len(vector_results)} 个结果。")
        logger.debug(
            "[DIAGNOSTIC] vector_results content: %s",
            json.dumps(vector_results, ensure_ascii=False, indent=2, default=str),
        )

        # 2. 关键词检索
        tokenized_query = list(jieba.cut_for_search(query))
        bm25_scores = self.bm25_index.get_scores(tokenized_query)
        top_n_indices = sorted(range(len(bm25_scores)), key=lambda i: bm25_scores[i], reverse=True)[: k * 2]
        bm25_results = [self.documents_map[self.doc_ids_for_bm25[i]] for i in top_n_indices]
        logger.info(f"BM25检索召回 {len(bm25_results)} 个结果。")
        logger.debug(
            "[DIAGNOSTIC] bm25_results content: %s",
            json.dumps(bm25_results, ensure_ascii=False, indent=2, default=str),
        )

        # 3. RRF 结果融合
        fused_scores = {}
        # 向量检索结果
        for i, doc in enumerate(vector_results):
            rank = i + 1
            article_id = doc.get("article_id")
            if article_id not in fused_scores:
                fused_scores[article_id] = 0
            fused_scores[article_id] += 0.5 * (1 / (rank + 60))

        # BM25结果
        for i, doc in enumerate(bm25_results):
            rank = i + 1
            article_id = doc.get("article_id")
            if article_id not in fused_scores:
                fused_scores[article_id] = 0
            fused_scores[article_id] += 0.5 * (1 / (rank + 60))

        sorted_results = sorted(fused_scores.items(), key=lambda item: item[1], reverse=True)

        hybrid_results = []
        for article_id, score in sorted_results[:k]:
            doc_info = self.documents_map.get(article_id)
            if doc_info:
                doc_info["fusion_score"] = score
                hybrid_results.append(doc_info)
        logger.info(f"混合检索完成，融合后返回 {len(hybrid_results)} 个结果。")
        logger.debug(
            "[DIAGNOSTIC] hybrid_results content: %s",
            json.dumps(hybrid_results, ensure_ascii=False, indent=2, default=str),
        )

        # 4. 重排 (可选)
        if self.use_reranker and self.reranker:
            reranked_results = self.rerank(query, hybrid_results)
            logger.info(f"重排完成，精选出 {len(reranked_results)} 个结果。")
            logger.debug(
                "[DIAGNOSTIC] reranked_results content: %s",
                json.dumps(reranked_results, ensure_ascii=False, indent=2, default=str),
            )
            return reranked_results[:rerank_k]
        else:
            return hybrid_results

    def rerank(self, query: str, documents: list[dict[str, any]], field: str = "summary") -> list[dict[str, any]]:
        """
        使用Cross-Encoder模型对文档列表进行重排。

        Args:
            query: 原始查询字符串。
            documents: 待重排的文档列表。
            field: 用于重排的文档字段。

        Returns:
            根据重排分数排序后的文档列表。
        """
        if not documents:
            return []

        logger.info(f"开始对 {len(documents)} 个文档进行重排...")
        pairs = [[query, doc[field]] for doc in documents if doc.get(field)]
        scores = self.reranker.predict(pairs)

        for doc, score in zip(documents, scores):
            doc["rerank_score"] = score

        sorted_docs = sorted(documents, key=lambda x: x["rerank_score"], reverse=True)
        return sorted_docs
