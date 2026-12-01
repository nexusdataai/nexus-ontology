"""TokenPlus / OpenAI-compatible URL helpers."""

from src.services.control_plane.llm_settings import (
    TOKENPLUS_DEFAULT_BASE,
    get_llm_base_url,
    normalize_openai_base_url,
)


def test_normalize_tokenplus_base_without_v1():
    assert normalize_openai_base_url("https://tokenplus.net") == TOKENPLUS_DEFAULT_BASE


def test_normalize_strips_chat_completions_suffix():
    assert (
        normalize_openai_base_url("https://tokenplus.net/v1/chat/completions")
        == TOKENPLUS_DEFAULT_BASE
    )


def test_tokenplus_gateway_default_base(monkeypatch):
    monkeypatch.setenv("LLM_CONNECTION_MODE", "gateway")
    monkeypatch.delenv("OPENAI_BASE_URL", raising=False)
    assert get_llm_base_url() == TOKENPLUS_DEFAULT_BASE