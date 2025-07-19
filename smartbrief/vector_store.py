# /Users/carpediem/project/Uncocoon/smartbrief/vector_store.py
import chromadb
from chromadb.utils import embedding_functions
from typing import List, Dict, Any

from smartbrief.logger_config import logger
from smartbrief.config import config_manager

class VectorStore:
    """
    负责所有与向量数据库 (ChromaDB) 的交互。

    该类封装了向量的创建、存储和检索，为RAG功能提供核心支持。
    """

    def __init__(self):
        """
        初始化 VectorStore 实例，并从配置文件正确加载所有API参数。
        """
        # --- ChromaDB 配置 ---
        db_config = config_manager.get("chromadb", {})
        self.db_path = db_config.get("path", "./chroma_db")
        self.collection_name = db_config.get("collection_name", "articles")

        # --- Embedding API 配置 ---
        embedding_config = config_manager.get("embedding_model", {})
        api_key = embedding_config.get("api_key")
        base_url = embedding_config.get("base_url")
        model_name = embedding_config.get("model_name")

        # 检查关键配置是否存在
        if not api_key or not base_url or not model_name:
            raise ValueError("Embedding model配置不完整 (api_key, base_url, model_name)。")

        # 初始化ChromaDB客户端
        self.client = chromadb.PersistentClient(path=self.db_path)
        
        # 初始化Embedding函数，并传入所有必需的参数
        self.embedding_function = embedding_functions.OpenAIEmbeddingFunction(
            api_key=api_key,
            api_base=base_url,
            model_name=model_name
        )

        # 获取或创建集合
        self.collection = self.client.get_or_create_collection(
            name=self.collection_name,
            embedding_function=self.embedding_function
        )
        logger.info(f"向量数据库已连接，集合 '{self.collection_name}' 已加载。")

    def add_article(self, article_id: int, summary: str):
        """
        将单个文章的摘要向量化并添加到数据库。
        """
        try:
            str_article_id = str(article_id)
            self.collection.add(
                ids=[str_article_id],
                documents=[summary],
                metadatas=[{"article_id": article_id}]
            )
            logger.debug(f"已将文章 ID {article_id} 的向量添加到ChromaDB。")
        except Exception as e:
            logger.error(f"向ChromaDB添加文章向量时出错: {e}")

    def query_similar_articles(self, query_text: str, n_results: int = 5) -> List[int]:
        """
        根据查询文本，检索最相似的文章ID。
        """
        try:
            results = self.collection.query(
                query_texts=[query_text],
                n_results=n_results
            )
            article_ids = [int(meta['article_id']) for meta in results['metadatas'][0]]
            return article_ids
        except Exception as e:
            logger.error(f"在ChromaDB中查询相似文章时出错: {e}")
            return []
