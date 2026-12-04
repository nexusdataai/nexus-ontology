"""
Shared LLM configuration for Copilot, journeys, and Knowledge Processor.

Two connection modes (Settings → Language model):
  - gateway — TokenPlus or another OpenAI-compatible API (base URL + key + model)
  - direct  — Vendor API keys (OpenAI, Anthropic, Google) via the OpenAI SDK where supported

Credentials live in Secrets Manager only; they are edited in Language model, not Secrets.
"""

from __future__ import annotations

import json
import os
import re
from typing import Any, Dict, List, Literal, Optional

from loguru import logger

try:
    from ...config.config_provider import CAPABILITY_NAME, get_config, is_aws_environment
except ImportError:
    CAPABILITY_NAME = os.getenv("CAPABILITY_NAME", "call-processing")

    def get_config():  # type: ignore
        raise RuntimeError("config_provider unavailable")

    def is_aws_environment() -> bool:  # type: ignore
        return bool(os.getenv("AWS_EXECUTION_ENV") or os.getenv("ECS_CONTAINER_METADATA_URI"))

ConnectionMode = Literal["gateway", "direct"]
DirectVendor = Literal["openai", "anthropic", "google"]
GatewayKind = Literal["tokenplus"]
EmbeddingProvider = Literal["openai", "ollama"]

DEFAULT_OLLAMA_EMBED_MODEL = "nomic-embed-text"
DEFAULT_OPENAI_EMBED_MODEL = "text-embedding-3-small"
DEFAULT_OPENAI_EMBED_DIMENSIONS = 1536
DEFAULT_OLLAMA_EMBED_DIMENSIONS = 768
DEFAULT_OLLAMA_BASE_URL = "http://127.0.0.1:11434"

cp_logger = logger.bind(component="control-plane")

GATEWAY_SECRET = "llm-gateway"

DIRECT_SECRET_PREFIX = "llm-direct"

DEFAULT_GATEWAY_CHAT_MODEL = "gpt-4o-mini"
DEFAULT_DIRECT_CHAT_MODEL = "gpt-4o-mini"
TOKENPLUS_DEFAULT_BASE = "https://tokenplus.net/v1"

DIRECT_VENDOR_DEFAULT_MODEL: Dict[str, str] = {
    "openai": "gpt-4o-mini",
    "anthropic": "claude-sonnet-4-6",
    "google": "gemini-2.5-flash",
}

# OpenAI Python SDK base_url when calling vendors directly (where supported).
DIRECT_VENDOR_BASE_URL: Dict[str, Optional[str]] = {
    "openai": None,
    "google": "https://generativelanguage.googleapis.com/v1beta/openai/",
    "anthropic": None,
}

# Curated from https://tokenplus.net/models (GET /v1/models) — common chat models only.
TOKENPLUS_MODEL_SUGGESTIONS: List[str] = [
    # OpenAI
    "gpt-4o-mini",
    "gpt-4o",
    "gpt-5-mini",
    "gpt-5.4-mini",
    "gpt-5.5",
    "gpt-5.6-luna",
    "o3",
    "o4-mini-deep-research",
    # Anthropic
    "claude-sonnet-4-6",
    "claude-sonnet-4-5",
    "claude-haiku-4-5",
    "claude-opus-4-6",
    "claude-sonnet-5-5",
    "claude-haiku-5-5",
    "claude-opus-4-7",
    # Google
    "gemini-2.5-flash",
    "gemini-2.5-pro",
    "gemini-2.5-flash-lite",
    "gemini-3-flash-preview",
    "gemini-3.5-flash",
    # DeepSeek (TokenPlus)
    "deepseek-v4-flash",
    "deepseek-v4-pro",
]

TOKENPLUS_GATEWAY_PROVIDER_LABELS: Dict[str, str] = {
    "openai": "OpenAI",
    "anthropic": "Anthropic",
    "google": "Google Gemini",
    "deepseek": "DeepSeek",
}

DIRECT_VENDOR_MODEL_SUGGESTIONS: Dict[str, List[str]] = {
    "openai": ["gpt-4o-mini", "gpt-4o", "gpt-5-mini", "gpt-5.6-luna", "o3"],
    "anthropic": [
        "claude-sonnet-4-6",
        "claude-sonnet-4-5",
        "claude-haiku-4-5",
        "claude-opus-4-6",
    ],
    "google": [
        "gemini-2.5-flash",
        "gemini-2.5-pro",
        "gemini-2.5-flash-lite",
        "gemini-3.5-flash",
    ],
}

_TOKENPLUS_MODEL_SKIP = re.compile(
    r"(?:^|[-_])(benefit|fable|codex|nano)(?:$|[-_])|deep-research|customtools|/",
    re.IGNORECASE,
)
_TOKENPLUS_MODEL_VENDOR = re.compile(
    r"^(?:gpt-|o[34]|claude-(?:sonnet|opus|haiku)-|gemini-|deepseek-v)",
    re.IGNORECASE,
)


def tokenplus_model_provider(model_id: str) -> str:
    """Map a TokenPlus model id to a UI provider bucket."""
    mid = str(model_id or "").strip().lower()
    if not mid:
        return "other"
    if mid.startswith("gpt-") or re.match(r"^o\d", mid):
        return "openai"
    if mid.startswith("claude-"):
        return "anthropic"
    if mid.startswith("gemini-"):
        return "google"
    if mid.startswith("deepseek"):
        return "deepseek"
    return "other"


def gateway_models_by_provider(models: List[Dict[str, str]]) -> Dict[str, List[str]]:
    """Group TokenPlus catalog ids by provider for Settings → Language model."""
    buckets: Dict[str, List[str]] = {key: [] for key in TOKENPLUS_GATEWAY_PROVIDER_LABELS}
    buckets["other"] = []
    for item in models:
        mid = str(item.get("id") or "").strip()
        if not mid:
            continue
        prov = tokenplus_model_provider(mid)
        if prov not in buckets:
            prov = "other"
        buckets[prov].append(mid)
    return {key: ids for key, ids in buckets.items() if ids}


def prioritize_tokenplus_models(models: List[Dict[str, str]]) -> List[Dict[str, str]]:
    """Pin curated common models first; append other mainstream vendor ids from the catalog."""
    by_id = {str(m.get("id") or "").strip(): m for m in models if m.get("id")}
    out: List[Dict[str, str]] = []
    seen: set[str] = set()
    for mid in TOKENPLUS_MODEL_SUGGESTIONS:
        if mid in by_id and mid not in seen:
            out.append(by_id[mid])
            seen.add(mid)
    extras = sorted(
        (
            m
            for mid, m in by_id.items()
            if mid not in seen
            and _TOKENPLUS_MODEL_VENDOR.search(mid)
            and not _TOKENPLUS_MODEL_SKIP.search(mid)
        ),
        key=lambda row: row.get("id", ""),
    )
    out.extend(extras)
    return out or [{"id": m, "name": m} for m in TOKENPLUS_MODEL_SUGGESTIONS]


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
    use_sm = (
        os.getenv("USE_LOCALSTACK", "").lower() == "true"
        or is_aws_environment()
        or os.getenv("ENVIRONMENT", "local") != "local"
    )
    if not use_sm and not os.getenv("USE_LOCALSTACK"):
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
    for k in ("api_key", "API_KEY", "OPENAI_API_KEY", "TOKENPLUS_API_KEY", "ANTHROPIC_API_KEY", "apiKey"):
        v = data.get(k)
        if isinstance(v, str) and v.strip():
            return v.strip()
    return ""


def _ssm_param(key: str) -> str:
    try:
        return (get_config()._get_ssm_param(key) or "").strip()  # type: ignore[attr-defined]
    except Exception:
        return ""


def get_connection_mode() -> ConnectionMode:
    v = _env("LLM_CONNECTION_MODE") or _ssm_param("llm/connection-mode")
    if v.lower() in ("direct", "gateway"):
        return v.lower()  # type: ignore[return-value]
    return "gateway"


def get_gateway_kind() -> GatewayKind:
    v = _ssm_param("llm/gateway") or _env("LLM_GATEWAY") or "tokenplus"
    return "tokenplus" if v.lower() == "tokenplus" else "tokenplus"


def get_direct_vendor() -> DirectVendor:
    v = _env("LLM_DIRECT_VENDOR") or _ssm_param("llm/direct-vendor")
    if v.lower() in ("openai", "anthropic", "google"):
        return v.lower()  # type: ignore[return-value]
    return "openai"


def get_llm_provider() -> str:
    """Summary string for APIs (gateway kind or direct vendor)."""
    if get_connection_mode() == "direct":
        return get_direct_vendor()
    return get_gateway_kind()


def _gateway_secret_data() -> Dict[str, Any]:
    return _read_secret_json(GATEWAY_SECRET)


def _direct_secret_data(vendor: str) -> Dict[str, Any]:
    return _read_secret_json(f"{DIRECT_SECRET_PREFIX}-{vendor}")


def get_llm_api_key() -> Optional[str]:
    mode = get_connection_mode()
    if mode == "gateway":
        key = _env("TOKENPLUS_API_KEY", "LLM_API_KEY")
        if key:
            return key
        return _key_from_mapping(_gateway_secret_data()) or None
    vendor = get_direct_vendor()
    if vendor == "openai":
        key = _env("OPENAI_API_KEY")
    elif vendor == "anthropic":
        key = _env("ANTHROPIC_API_KEY")
    else:
        key = _env("GOOGLE_API_KEY", "GEMINI_API_KEY")
    if key:
        return key
    return _key_from_mapping(_direct_secret_data(vendor)) or None


def get_llm_base_url() -> Optional[str]:
    if get_connection_mode() == "direct":
        vendor = get_direct_vendor()
        override = _env("OPENAI_BASE_URL", "LLM_BASE_URL")
        if override:
            return normalize_openai_base_url(override)
        base = DIRECT_VENDOR_BASE_URL.get(vendor)
        return normalize_openai_base_url(base) if base else None

    explicit = _env("OPENAI_BASE_URL", "LLM_BASE_URL")
    if explicit:
        return normalize_openai_base_url(explicit)

    gw = _gateway_secret_data()
    secret_base = str(gw.get("base_url") or "").strip()
    if secret_base:
        return normalize_openai_base_url(secret_base)

    ssm_base = _ssm_param("llm/base-url")
    if ssm_base:
        return normalize_openai_base_url(ssm_base)

    if get_gateway_kind() == "tokenplus":
        return TOKENPLUS_DEFAULT_BASE
    return None


def get_direct_chat_model(vendor: Optional[str] = None) -> str:
    vname = vendor or get_direct_vendor()
    data = _direct_secret_data(vname)
    for key in ("chat_model", "model"):
        stored = str(data.get(key) or "").strip()
        if stored:
            return stored
    if vname == get_direct_vendor():
        env_model = _env("LLM_CHAT_MODEL", "OPENAI_MODEL")
        if env_model:
            return env_model
        ssm_model = _ssm_param("llm/chat-model")
        if ssm_model:
            return ssm_model
    return DIRECT_VENDOR_DEFAULT_MODEL.get(vname, DEFAULT_DIRECT_CHAT_MODEL)


def get_direct_chat_models() -> Dict[str, str]:
    return {v: get_direct_chat_model(v) for v in DIRECT_VENDOR_DEFAULT_MODEL}


def get_chat_model() -> str:
    if get_connection_mode() == "direct":
        return get_direct_chat_model()

    for src in (
        lambda: _env("LLM_CHAT_MODEL", "OPENAI_MODEL"),
        lambda: str(_gateway_secret_data().get("chat_model") or "").strip(),
        lambda: str(_gateway_secret_data().get("model") or "").strip(),
    ):
        v = src()
        if v:
            return v
    v = _ssm_param("llm/chat-model")
    if v:
        return v
    return DEFAULT_GATEWAY_CHAT_MODEL


def get_embedding_provider() -> EmbeddingProvider:
    v = _env("LLM_EMBEDDING_PROVIDER") or _ssm_param("llm/embedding-provider")
    if v:
        low = v.strip().lower()
        if low in ("ollama", "local"):
            return "ollama"
        if low == "openai":
            return "openai"
    return "openai"


def get_ollama_base_url() -> str:
    v = (
        _env("OLLAMA_BASE_URL", "LLM_OLLAMA_BASE_URL")
        or _ssm_param("llm/ollama-base-url")
    )
    return (v or DEFAULT_OLLAMA_BASE_URL).rstrip("/")


def get_embedding_dimensions() -> int:
    v = _env("LLM_EMBEDDING_DIMENSIONS") or _ssm_param("llm/embedding-dimensions")
    if v:
        try:
            return int(v)
        except ValueError:
            cp_logger.warning(f"Invalid LLM_EMBEDDING_DIMENSIONS={v!r}, using default")
    if get_embedding_provider() == "ollama":
        return DEFAULT_OLLAMA_EMBED_DIMENSIONS
    return DEFAULT_OPENAI_EMBED_DIMENSIONS


def get_embedding_model() -> str:
    v = _env("LLM_EMBEDDING_MODEL", "OPENAI_EMBEDDING_MODEL") or _ssm_param("llm/embedding-model")
    if v:
        return v
    if get_embedding_provider() == "ollama":
        return DEFAULT_OLLAMA_EMBED_MODEL
    return DEFAULT_OPENAI_EMBED_MODEL


def openai_client_kwargs() -> Dict[str, Any]:
    """Keyword arguments for ``openai.OpenAI(...)`` (gateway or direct)."""
    kwargs: Dict[str, Any] = {"api_key": get_llm_api_key()}
    base = get_llm_base_url()
    if base:
        kwargs["base_url"] = base
    return kwargs


def list_tokenplus_models_sync() -> List[Dict[str, str]]:
    if get_connection_mode() != "gateway":
        return [{"id": m, "name": m} for m in TOKENPLUS_MODEL_SUGGESTIONS]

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
        return prioritize_tokenplus_models(out) if out else [
            {"id": m, "name": m} for m in TOKENPLUS_MODEL_SUGGESTIONS
        ]
    except Exception as exc:
        cp_logger.warning(f"TokenPlus model list failed ({url}): {exc}")
        return [{"id": m, "name": m} for m in TOKENPLUS_MODEL_SUGGESTIONS]


def direct_vendor_key_configured(vendor: str) -> bool:
    if _key_from_mapping(_direct_secret_data(vendor)):
        return True
    if vendor == "openai":
        return bool(_env("OPENAI_API_KEY"))
    if vendor == "anthropic":
        return bool(_env("ANTHROPIC_API_KEY"))
    return bool(_env("GOOGLE_API_KEY", "GEMINI_API_KEY"))


def _get_openai_key() -> Optional[str]:
    return get_llm_api_key()