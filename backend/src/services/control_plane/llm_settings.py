"""
Shared LLM configuration: API key, OpenAI-compatible base URL, and chat model.

Supports OpenAI, TokenPlus (https://tokenplus.net), and other OpenAI-compatible
gateways. Keys may live in environment variables, the ``llm-provider`` secret
(Settings → Secrets), or the legacy ``openai`` secret.
"""

from __future__ import annotations

import json
import os
from typing import Any, Dict, List, Optional

from loguru import logger

try:
    from ...config.config_provider import CAPABILITY_NAME, get_config, is_aws_environment
except ImportError:
    CAPABILITY_NAME = os.getenv("CAPABILITY_NAME", "call-processing")

    def get_config():  # type: ignore
        raise RuntimeError("config_provider unavailable")

    def is_aws_environment() -> bool:  # type: ignore
        return bool(os.getenv("AWS_EXECUTION_ENV") or os.getenv("ECS_CONTAINER_METADATA_URI"))

cp_logger = logger.bind(component="control-plane")

DEFAULT_CHAT_MODEL = "deepseek-v4-flash"
DEFAULT_OPENAI_CHAT_MODEL = "gpt-4o-mini"
TOKENPLUS_DEFAULT_BASE = "https://tokenplus.net/v1"

# Fallback when /v1/models cannot be called (offline dev, missing key).
TOKENPLUS_MODEL_SUGGESTIONS: List[str] = [
    "deepseek-v4-flash",
    "deepseek-v4-pro",
    "deepseek-chat",
    "gpt-4o",
    "gpt-4o-mini",
    "claude-sonnet-4-6",
]


def normalize_openai_base_url(url: Optional[str]) -> Optional[str]:
    if not url or not str(url).strip():
        return None
    u = str(url).strip().rstrip("/")
    if u.endswith("/chat/completions"):
        u = u[: -len("/chat/completions")].rstrip("/")
    if not u.endswith("/v1"):
        u = f"{u}/v1"
    return u


def _env(*names: str) -> str:
    for name in names:
        v = os.getenv(name, "").strip()
        if v:
            return v
    return ""


def _load_secrets_loader():
    try:
        from ...config.secrets_loader import SecretsLoader
    except ImportError:
        return None
    region = os.getenv("AWS_REGION", "us-east-1")
    return SecretsLoader(region=region, cache_ttl=0)


def _read_secret_json(secret_suffix: str) -> Dict[str, Any]:
    """Load a JSON secret from env-specific Secrets Manager paths."""
    use_sm = (
        os.getenv("USE_LOCALSTACK", "").lower() == "true"
        or is_aws_environment()
        or os.getenv("ENVIRONMENT", "local") != "local"
    )
    if not use_sm and not os.getenv("USE_LOCALSTACK"):
        # Local dev: optional inline JSON in env
        raw = os.getenv(f"SECRET_{secret_suffix.upper().replace('-', '_')}", "")
        if raw.startswith("{"):
            try:
                return json.loads(raw)
            except json.JSONDecodeError:
                pass
        return {}

    loader = _load_secrets_loader()
    if not loader:
        return {}

    env = os.getenv("ENVIRONMENT", "prod")
    secrets_prefix = os.getenv("SECRETS_PREFIX", f"{CAPABILITY_NAME}/{env}/").rstrip("/")
    patterns = [
        f"{secrets_prefix}/{secret_suffix}",
        f"{CAPABILITY_NAME}/{env}/{secret_suffix}",
    ]
    for name in patterns:
        try:
            raw = loader.get_secret(name, parse_json=True)
            if isinstance(raw, dict):
                return raw
        except Exception:
            continue
    return {}


def _key_from_mapping(data: Dict[str, Any]) -> str:
    for k in ("api_key", "API_KEY", "OPENAI_API_KEY", "TOKENPLUS_API_KEY", "apiKey"):
        v = data.get(k)
        if isinstance(v, str) and v.strip():
            return v.strip()
    return ""


def get_llm_provider() -> str:
    """openai | tokenplus | custom"""
    v = _env("LLM_PROVIDER")
    if v:
        return v.lower()
    try:
        cfg = get_config()
        v = (cfg._get_ssm_param("llm/provider") or "").strip().lower()  # type: ignore[attr-defined]
        if v:
            return v
    except Exception:
        pass
    # Infer TokenPlus from base URL or key env name
    if _env("TOKENPLUS_API_KEY"):
        return "tokenplus"
    base = _env("OPENAI_BASE_URL", "LLM_BASE_URL")
    if "tokenplus" in base.lower():
        return "tokenplus"
    llm_secret = _read_secret_json("llm-provider")
    secret_base = str(llm_secret.get("base_url") or "").lower()
    if "tokenplus" in secret_base:
        return "tokenplus"
    return "openai"


def get_llm_api_key() -> Optional[str]:
    """Resolve the chat-completions API key (fresh on every call for rotation)."""
    key = _env("TOKENPLUS_API_KEY", "OPENAI_API_KEY", "LLM_API_KEY")
    if key:
        return key

    for suffix in ("llm-provider", "openai"):
        key = _key_from_mapping(_read_secret_json(suffix))
        if key:
            return key

    return None


def get_llm_base_url() -> Optional[str]:
    """OpenAI SDK ``base_url`` (must end with ``/v1`` for TokenPlus)."""
    explicit = _env("OPENAI_BASE_URL", "LLM_BASE_URL")
    if explicit:
        return normalize_openai_base_url(explicit)

    llm_secret = _read_secret_json("llm-provider")
    secret_base = str(llm_secret.get("base_url") or "").strip()
    if secret_base:
        return normalize_openai_base_url(secret_base)

    try:
        cfg = get_config()
        ssm_base = (cfg._get_ssm_param("llm/base-url") or "").strip()  # type: ignore[attr-defined]
        if ssm_base:
            return normalize_openai_base_url(ssm_base)
    except Exception:
        pass

    provider = get_llm_provider()
    if provider == "tokenplus":
        return TOKENPLUS_DEFAULT_BASE
    return None


def get_chat_model() -> str:
    """Model id passed to chat/completions."""
    for src in (
        lambda: _env("LLM_CHAT_MODEL", "OPENAI_MODEL"),
        lambda: str(_read_secret_json("llm-provider").get("chat_model") or "").strip(),
        lambda: str(_read_secret_json("llm-provider").get("model") or "").strip(),
    ):
        try:
            v = src()
            if v:
                return v
        except Exception:
            pass
    try:
        cfg = get_config()
        v = (cfg._get_ssm_param("llm/chat-model") or "").strip()  # type: ignore[attr-defined]
        if v:
            return v
    except Exception:
        pass
    if get_llm_provider() == "tokenplus":
        return DEFAULT_CHAT_MODEL
    return DEFAULT_OPENAI_CHAT_MODEL


def get_embedding_model() -> str:
    v = _env("LLM_EMBEDDING_MODEL", "OPENAI_EMBEDDING_MODEL")
    if v:
        return v
    try:
        cfg = get_config()
        v = (cfg._get_ssm_param("llm/embedding-model") or "").strip()  # type: ignore[attr-defined]
        if v:
            return v
    except Exception:
        pass
    return "text-embedding-3-small"


def openai_client_kwargs() -> Dict[str, Any]:
    """Keyword arguments for ``openai.OpenAI(...)``."""
    kwargs: Dict[str, Any] = {"api_key": get_llm_api_key()}
    base = get_llm_base_url()
    if base:
        kwargs["base_url"] = base
    return kwargs


def list_tokenplus_models_sync() -> List[Dict[str, str]]:
    """Call GET /v1/models using the configured key and base URL."""
    key = get_llm_api_key()
    if not key:
        return [{"id": m, "name": m} for m in TOKENPLUS_MODEL_SUGGESTIONS]

    base = get_llm_base_url() or TOKENPLUS_DEFAULT_BASE
    url = f"{base.rstrip('/')}/models"
    try:
        import httpx

        resp = httpx.get(url, headers={"Authorization": f"Bearer {key}"}, timeout=20.0)
        resp.raise_for_status()
        payload = resp.json()
        data = payload.get("data") or payload.get("models") or []
        out: List[Dict[str, str]] = []
        for item in data:
            if isinstance(item, str):
                out.append({"id": item, "name": item})
            elif isinstance(item, dict):
                mid = str(item.get("id") or item.get("name") or "")
                if mid:
                    out.append({"id": mid, "name": str(item.get("name") or mid)})
        return out or [{"id": m, "name": m} for m in TOKENPLUS_MODEL_SUGGESTIONS]
    except Exception as exc:
        cp_logger.warning(f"TokenPlus model list failed ({url}): {exc}")
        return [{"id": m, "name": m} for m in TOKENPLUS_MODEL_SUGGESTIONS]


# Backward-compatible name used across the codebase/tests.
def _get_openai_key() -> Optional[str]:
    return get_llm_api_key()