"""
Embedding Service for the AI Control Plane.

Generates text embeddings using OpenAI's text-embedding-3-small model.
Used to embed FDW schema metadata, TMF specs, and business policies
for semantic retrieval by the RAG layer.
"""

import os
import json
from typing import List, Optional

from loguru import logger

try:
    import openai
    OPENAI_AVAILABLE = True
except ImportError:
    OPENAI_AVAILABLE = False

try:
    from ...config.config_provider import get_config
    CONFIG_AVAILABLE = True
except ImportError:
    CONFIG_AVAILABLE = False

cp_logger = logger.bind(component="control-plane")

EMBEDDING_DIMENSIONS = 1536


from .llm_settings import (
    get_embedding_model,
    get_llm_base_url,
    openai_client_kwargs,
    _get_openai_key,
)


class EmbeddingService:
    """Generates embeddings via OpenAI text-embedding-3-small."""

    def __init__(self, api_key: Optional[str] = None):
        # See LLMClient.__init__ for the rationale: explicit key honored
        # for the lifetime of the instance; otherwise resolved fresh on
        # every access so secret rotations propagate without restart.
        self._explicit_api_key = api_key
        self._client = None
        self._client_key: Optional[str] = None
        self._client_base: Optional[str] = None

    @property
    def _api_key(self) -> Optional[str]:
        return self._explicit_api_key or _get_openai_key()

    @property
    def available(self) -> bool:
        return OPENAI_AVAILABLE and bool(self._api_key)

    def _ensure_client(self):
        if not OPENAI_AVAILABLE:
            raise RuntimeError("openai package not installed")
        key = self._api_key
        if not key:
            raise RuntimeError("OpenAI API key not configured")
        base = get_llm_base_url()
        client_sig = (key, base)
        if self._client is None or (self._client_key, self._client_base) != client_sig:
            kwargs = openai_client_kwargs()
            if not kwargs.get("api_key"):
                kwargs["api_key"] = key
            self._client = openai.OpenAI(**kwargs)
            self._client_key = key
            self._client_base = base

    def embed_text(self, text: str) -> List[float]:
        self._ensure_client()
        resp = self._client.embeddings.create(
            input=text,
            model=get_embedding_model(),
        )
        return resp.data[0].embedding

    def embed_batch(self, texts: List[str], batch_size: int = 100) -> List[List[float]]:
        self._ensure_client()
        all_embeddings: List[List[float]] = []
        for i in range(0, len(texts), batch_size):
            batch = texts[i : i + batch_size]
            resp = self._client.embeddings.create(
                input=batch,
                model=get_embedding_model(),
            )
            all_embeddings.extend([d.embedding for d in resp.data])
        cp_logger.info(f"Generated {len(all_embeddings)} embeddings")
        return all_embeddings


_service: Optional[EmbeddingService] = None


def get_embedding_service() -> EmbeddingService:
    global _service
    if _service is None:
        _service = EmbeddingService()
    return _service
