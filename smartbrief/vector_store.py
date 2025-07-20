# /Users/carpediem/project/Uncocoon/smartbrief/vector_store.py
import lancedb
from typing import List
import pandas as pd
import pyarrow as pa
from openai import OpenAI

from smartbrief.logger_config import logger
from smartbrief.config import config_manager

class VectorStore:
    """
    负责所有与向量数据库 (LanceDB) 的交互。

    该类封装了向量的创建、存储和检索，为RAG功能提供核心支持。
    """

    def __init__(self):
        """
        初始化 VectorStore 实例，并从配置文件正确加载所有API参数。
        """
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
            raise ValueError("Embedding model配置不完整 (api_key, base_url, model_name, embedding_dim)。")

        # 初始化 OpenAI 客户端
        self.openai_client = OpenAI(api_key=api_key, base_url=base_url)

        # 初始化LanceDB客户端
        self.db = lancedb.connect(self.db_path)
        
        # 使用 PyArrow 定义数据模式
        self.schema = pa.schema([
            pa.field("id", pa.int64()),
            pa.field("summary", pa.string()),
            pa.field("vector", pa.list_(pa.float32(), list_size=self.embedding_dim))
        ])

        # 获取或创建表
        try:
            self.table = self.db.open_table(self.collection_name)
            logger.info(f"向量数据库已连接，并成功打开表 '{self.collection_name}'。")
        except ValueError:
            self.table = self.db.create_table(
                self.collection_name, 
                schema=self.schema, 
                mode="overwrite"
            )
            logger.info(f"向量数据库已连接，并成功创建表 '{self.collection_name}'。")


    def get_embedding(self, text: str) -> List[float]:
        """
        使用配置的嵌入模型为给定文本生成向量，并根据配置进行降维。
        """
        try:
            response = self.openai_client.embeddings.create(
                input=[text],
                model=self.model_name
            )
            full_embedding = response.data[0].embedding
            # 降维：截取前 embedding_dim 个维度
            return full_embedding[:self.embedding_dim]
        except Exception as e:
            logger.error(f"生成文本嵌入时出错: {e}")
            raise

    def add_article(self, article_id: int, summary: str):
        """
        将单个文章的摘要向量化并添加到数据库。
        """
        try:
            vector = self.get_embedding(summary)
            self.table.add(pd.DataFrame([{
                "id": article_id,
                "summary": summary,
                "vector": vector
            }]))
            logger.debug(f"已将文章 ID {article_id} 的向量添加到LanceDB。")
        except Exception as e:
            logger.error(f"向LanceDB添加文章向量时出错: {e}")

    def query_similar_articles(self, query_text: str, n_results: int = 5) -> List[int]:
        """
        根据查询文本，检索最相似的文章ID。
        """
        try:
            query_vector = self.get_embedding(query_text)
            
            results = self.table.search(query_vector).metric("cosine").limit(n_results).to_df()
            
            if not results.empty:
                article_ids = results['id'].astype(int).tolist()
                return article_ids
            return []
        except Exception as e:
            logger.error(f"在LanceDB中查询相似文章时出错: {e}")
            return []