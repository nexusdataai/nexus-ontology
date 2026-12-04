"""Ollama embedding provider."""

from unittest.mock import MagicMock

import pytest


def test_ollama_embed_batch(monkeypatch):
    from src.services.control_plane import embedding_service as mod

    monkeypatch.setattr(
        "src.services.control_plane.embedding_service.get_embedding_provider",
        lambda: "ollama",
    )
    monkeypatch.setattr(
        "src.services.control_plane.embedding_service.get_embedding_model",
        lambda: "nomic-embed-text",
    )
    monkeypatch.setattr(
        "src.services.control_plane.embedding_service.get_embedding_dimensions",
        lambda: 768,
    )
    monkeypatch.setattr(
        "src.services.control_plane.embedding_service.get_ollama_base_url",
        lambda: "http://ollama.test:11434",
    )

    mock_resp = MagicMock()
    mock_resp.raise_for_status = MagicMock()
    mock_resp.json.return_value = {
        "embeddings": [[0.1] * 768, [0.2] * 768],
    }
    mock_client = MagicMock()
    mock_client.post.return_value = mock_resp
    mock_cm = MagicMock()
    mock_cm.__enter__ = MagicMock(return_value=mock_client)
    mock_cm.__exit__ = MagicMock(return_value=False)
    monkeypatch.setattr(mod.httpx, "Client", lambda **kwargs: mock_cm)

    svc = mod.EmbeddingService()
    assert svc.available is True
    vecs = svc.embed_batch(["a", "b"])
    assert len(vecs) == 2
    assert len(vecs[0]) == 768
    mock_client.post.assert_called_once()
    call_json = mock_client.post.call_args[1]["json"]
    assert call_json["model"] == "nomic-embed-text"
    assert call_json["input"] == ["a", "b"]


def test_openai_still_requires_key(monkeypatch):
    from src.services.control_plane import embedding_service as mod

    monkeypatch.setattr(
        "src.services.control_plane.embedding_service.get_embedding_provider",
        lambda: "openai",
    )
    monkeypatch.setattr(mod, "_get_openai_key", lambda: None)
    svc = mod.EmbeddingService()
    assert svc.available is False
    with pytest.raises(RuntimeError, match="OpenAI API key not configured"):
        svc._ensure_client()