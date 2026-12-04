"""
Embedding Service for the AI Control Plane.

Supports:
  - openai — OpenAI-compatible /v1/embeddings (TokenPlus, direct OpenAI, etc.)
  - ollama — Local Ollama POST /api/embed (e.g. nomic-embed-text, 768 dims)
"""

from __future__ import annotations

from typing import List, Optional

import httpx
from loguru import logger

try:
    import openai

    OPENAI_AVAILABLE = True
except ImportError:
    OPENAI_AVAILABLE = False

cp_logger = logger.bind(component="control-plane")

from .llm_settings import (
    get_embedding_dimensions,
    get_embedding_model,
    get_embedding_provider,
    get_llm_base_url,
    get_ollama_base_url,
    openai_client_kwargs,
    _get_openai_key,
)


def embedding_dimensions() -> int:
    """Active pgvector / embedding width (1536 OpenAI default, 768 Ollama nomic)."""
    return get_embedding_dimensions()


class EmbeddingService:
    """Text embeddings for Knowledge Processor and control-plane RAG."""

    def __init__(self, api_key: Optional[str] = None):
        self._explicit_api_key = api_key
        self._client = None
        self._client_key: Optional[str] = None
        self._client_base: Optional[str] = None

    @property
    def provider(self) -> str:
        return get_embedding_provider()

    @property
    def _api_key(self) -> Optional[str]:
        return self._explicit_api_key or _get_openai_key()

    @property
    def available(self) -> bool:
        if get_embedding_provider() == "ollama":
            return True
        return OPENAI_AVAILABLE and bool(self._api_key)

    def _ensure_client(self):
        if get_embedding_provider() == "ollama":
            return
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

    def _embed_ollama_batch(self, texts: List[str]) -> List[List[float]]:
        model = get_embedding_model()
        base = get_ollama_base_url()
        url = f"{base}/api/embed"
        dims = get_embedding_dimensions()
        timeout = httpx.Timeout(120.0, connect=10.0)
        with httpx.Client(timeout=timeout) as client:
            resp = client.post(url, json={"model": model, "input": texts})
            resp.raise_for_status()
            payload = resp.json()
        vectors = payload.get("embeddings") or []
        if not vectors and payload.get("embedding"):
            vectors = [payload["embedding"]]
        if len(vectors) != len(texts):
            raise RuntimeError(
                f"Ollama returned {len(vectors)} embeddings for {len(texts)} inputs"
            )
        for vec in vectors:
            if len(vec) != dims:
                raise RuntimeError(
                    f"Ollama model {model} produced dim {len(vec)}, "
                    f"expected LLM_EMBEDDING_DIMENSIONS={dims}"
                )
        return vectors

    def embed_text(self, text: str) -> List[float]:
        if get_embedding_provider() == "ollama":
            return self._embed_ollama_batch([text])[0]
        self._ensure_client()
        resp = self._client.embeddings.create(
            input=text,
            model=get_embedding_model(),
        )
        return resp.data[0].embedding

    def embed_batch(self, texts: List[str], batch_size: int = 100) -> List[List[float]]:
        if not texts:
            return []
        if get_embedding_provider() == "ollama":
            all_embeddings: List[List[float]] = []
            ollama_batch = min(batch_size, 32)
            for i in range(0, len(texts), ollama_batch):
                batch = texts[i : i + ollama_batch]
                all_embeddings.extend(self._embed_ollama_batch(batch))
            cp_logger.info(
                f"Generated {len(all_embeddings)} embeddings via Ollama ({get_embedding_model()})"
            )
            return all_embeddings

        self._ensure_client()
        all_embeddings = []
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