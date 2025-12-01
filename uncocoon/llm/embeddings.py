from typing import List, Optional

from langchain_core.embeddings import Embeddings
from openai import OpenAI

from uncocoon.config import get_config_manager


class BypassTokenEmbeddings(Embeddings):
    """
    简单的 Embeddings 实现，直接调用 OpenAI 兼容接口，不依赖 tiktoken。
    """

    def __init__(self, config_manager: Optional[object] = None):
        cfg = config_manager or get_config_manager()
        embedding_cfg = cfg.get("embedding_model", {}) if hasattr(cfg, "get") else {}
        api_key = embedding_cfg.get("api_key")
        base_url = embedding_cfg.get("base_url")
        model_name = embedding_cfg.get("model_name")
        if not all([api_key, base_url, model_name]):
            raise ValueError("Embedding 模型配置不完整 (api_key, base_url, model_name)")

        self.model_name = model_name
        self.client = OpenAI(api_key=api_key, base_url=base_url)

    def embed_documents(self, texts: List[str]) -> List[List[float]]:
        resp = self.client.embeddings.create(input=texts, model=self.model_name)
        return [d.embedding for d in resp.data]

    def embed_query(self, text: str) -> List[float]:
        return self.embed_documents([text])[0]
