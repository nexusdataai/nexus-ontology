"""TokenPlus / OpenAI-compatible URL helpers."""

from src.services.control_plane.llm_settings import (
    TOKENPLUS_DEFAULT_BASE,
    TOKENPLUS_MODEL_SUGGESTIONS,
    get_llm_base_url,
    normalize_openai_base_url,
    prioritize_tokenplus_models,
    tokenplus_model_provider,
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


def test_tokenplus_suggestions_include_main_vendors():
    joined = " ".join(TOKENPLUS_MODEL_SUGGESTIONS)
    assert "gpt-4o-mini" in TOKENPLUS_MODEL_SUGGESTIONS
    assert "claude-sonnet" in joined
    assert any(m.startswith("gemini-") for m in TOKENPLUS_MODEL_SUGGESTIONS)


def test_tokenplus_model_provider_buckets():
    assert tokenplus_model_provider("gpt-5.6-luna") == "openai"
    assert tokenplus_model_provider("claude-sonnet-4-6") == "anthropic"
    assert tokenplus_model_provider("gemini-2.5-flash") == "google"
    assert tokenplus_model_provider("deepseek-v4-flash") == "deepseek"


def test_prioritize_tokenplus_models_pins_curated_first():
    catalog = [
        {"id": "claude-fable-5", "name": "claude-fable-5"},
        {"id": "gpt-4o-mini", "name": "gpt-4o-mini"},
        {"id": "gpt-5.4-benefit", "name": "gpt-5.4-benefit"},
        {"id": "gemini-2.5-flash", "name": "gemini-2.5-flash"},
    ]
    ordered = prioritize_tokenplus_models(catalog)
    ids = [m["id"] for m in ordered]
    assert ids[0] == "gpt-4o-mini"
    assert "claude-fable-5" not in ids
    assert "gpt-5.4-benefit" not in ids
    assert "gemini-2.5-flash" in ids