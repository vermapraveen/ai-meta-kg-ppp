"""LLM access: generic LLM Gateway (OAuth client-credentials, OpenAI-compatible), deterministic mock, response cache.

Authenticates via client-credentials token exchange (LLM_CLIENT_ID / LLM_CLIENT_SECRET -> bearer token from
the token endpoint; LLM_ENDPOINT + LLM_MODEL_NAME for the gateway).
Secrets are read from the environment (optionally loaded from a gitignored .env) and are never logged.
"""

import hashlib
import json
import logging
import os
import ssl
import time
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol

from .paths import ROOT

log = logging.getLogger(__name__)

REQUIRED_ENV = ("LLM_CLIENT_ID", "LLM_CLIENT_SECRET", "LLM_ENDPOINT", "LLM_MODEL_NAME")
DEFAULT_TOKEN_URL = os.getenv("LLM_TOKEN_URL", "")


class LLMNotConfigured(RuntimeError):
    pass


class LLMError(RuntimeError):
    pass


@dataclass
class LLMResponse:
    text: str
    model: str
    prompt_tokens: int
    completion_tokens: int
    latency_ms: float
    cached: bool = False


class LLMClient(Protocol):
    model: str

    def chat(self, messages: list[dict], *, name: str, max_tokens: int | None = None) -> LLMResponse: ...


def estimate_tokens(text: str) -> int:
    """Rough token estimate (chars / 4) used for budgets when the provider reports no usage."""
    return max(1, len(text) // 4)


def load_env(path: Path | None = None) -> list[str]:
    """Load KEY=VALUE lines from a .env file without overriding existing variables. Returns the keys loaded."""
    path = path or Path(os.getenv("AIMKG_ENV_FILE", ROOT / ".env"))
    if not path.exists():
        return []
    loaded = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.removeprefix("export ").split("=", 1)
        key, value = key.strip(), value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value
            loaded.append(key)
    return loaded


def _ssl_context():
    custom = os.getenv("LLM_CERT_PATH")
    if custom:
        return ssl.create_default_context(cafile=custom)
    import truststore
    return truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)


class GatewayLLM:
    """OpenAI-compatible chat completions against an OAuth-authenticated LLM Gateway."""

    def __init__(self, client_id: str, client_secret: str, endpoint: str, model: str,
                 token_url: str = DEFAULT_TOKEN_URL, timeout: float = 120.0, temperature: float | None = None):
        import httpx
        self._client_id, self._client_secret = client_id, client_secret
        self.endpoint = endpoint.rstrip("/") + "/"
        self.model = model
        self._wire_model = model.removeprefix("openai/")
        self._token_url, self._timeout, self._temperature = token_url, timeout, temperature
        self._token: str | None = None
        self._valid_until = 0.0
        self._http = httpx.Client(verify=_ssl_context(), timeout=timeout)

    @classmethod
    def from_env(cls) -> "GatewayLLM":
        load_env()
        missing = [k for k in REQUIRED_ENV if not os.getenv(k)]
        if missing:
            raise LLMNotConfigured(f"missing environment variables: {', '.join(missing)} (see .env.example)")
        temperature = os.getenv("AIMKG_LLM_TEMPERATURE") or os.getenv("LLM_TEMPERATURE")
        return cls(os.environ["LLM_CLIENT_ID"],
                   os.environ["LLM_CLIENT_SECRET"],
                   os.environ["LLM_ENDPOINT"],
                   os.environ["LLM_MODEL_NAME"],
                   token_url=os.getenv("LLM_TOKEN_URL", DEFAULT_TOKEN_URL),
                   temperature=float(temperature) if temperature else None)

    def _bearer(self) -> str:
        if self._token and time.time() < self._valid_until - 30:
            return self._token
        if not self._token_url:
            raise LLMError("LLM_TOKEN_URL is not set (specify in .env)")
        resp = self._http.post(self._token_url, data={"grant_type": "client_credentials"},
                               auth=(self._client_id, self._client_secret),
                               headers={"Content-Type": "application/x-www-form-urlencoded"}, timeout=15)
        if resp.status_code != 200:
            raise LLMError(f"token request failed: HTTP {resp.status_code}")
        body = resp.json()
        self._token = body.get("access_token")
        if not self._token:
            raise LLMError("token response had no access_token")
        self._valid_until = time.time() + float(body.get("expires_in") or 300)
        return self._token

    def chat(self, messages: list[dict], *, name: str, max_tokens: int | None = None) -> LLMResponse:
        payload: dict = {"model": self._wire_model, "messages": messages}
        if max_tokens:
            payload["max_tokens"] = max_tokens
        if self._temperature is not None:
            payload["temperature"] = self._temperature
        started = time.perf_counter()
        for attempt in range(3):
            resp = self._http.post(self.endpoint + "chat/completions", json=payload, headers={
                "Authorization": f"Bearer {self._bearer()}", "x-correlation-id": str(uuid.uuid4())})
            if resp.status_code == 401 and attempt == 0:
                self._token = None
                continue
            if resp.status_code in (429, 500, 502, 503, 504) and attempt < 2:
                time.sleep(2 ** attempt)
                continue
            break
        if resp.status_code != 200:
            raise LLMError(f"{name}: gateway HTTP {resp.status_code}: {resp.text[:300]}")
        body = resp.json()
        text = (body["choices"][0]["message"].get("content") or "").strip()
        if not text:
            raise LLMError(f"{name}: empty completion")
        usage = body.get("usage") or {}
        log.info("llm %s model=%s %.0fms", name, self.model, (time.perf_counter() - started) * 1000)
        return LLMResponse(text, body.get("model", self.model),
                           int(usage.get("prompt_tokens") or estimate_tokens(json.dumps(messages))),
                           int(usage.get("completion_tokens") or estimate_tokens(text)),
                           (time.perf_counter() - started) * 1000)


Responder = Callable[[list[dict]], str]


@dataclass
class MockLLM:
    """Deterministic offline LLM. `responses` maps call names to a fixed string or a function of the messages."""

    responses: dict[str, str | Responder] = field(default_factory=dict)
    default: str | Responder = "I don't know."
    model: str = "mock"
    calls: list[tuple[str, list[dict]]] = field(default_factory=list)

    def chat(self, messages: list[dict], *, name: str, max_tokens: int | None = None) -> LLMResponse:
        self.calls.append((name, messages))
        r = self.responses.get(name, self.default)
        text = r(messages) if callable(r) else r
        return LLMResponse(text, self.model, estimate_tokens(json.dumps(messages)), estimate_tokens(text), 0.0)


class CachedLLM:
    """Content-addressed response cache: identical (model, messages, params) replay the stored response.

    Makes LLM-backed pipelines idempotent and reproducible; delete the cache directory to force fresh calls.
    """

    def __init__(self, inner: LLMClient, cache_dir: Path):
        self.inner, self.cache_dir, self.model = inner, cache_dir, inner.model

    def key(self, messages: list[dict], max_tokens: int | None) -> str:
        blob = json.dumps({"model": self.model, "messages": messages, "max_tokens": max_tokens}, sort_keys=True)
        return hashlib.sha256(blob.encode()).hexdigest()

    def chat(self, messages: list[dict], *, name: str, max_tokens: int | None = None) -> LLMResponse:
        path = self.cache_dir / f"{self.key(messages, max_tokens)}.json"
        if path.exists():
            d = json.loads(path.read_text(encoding="utf-8"))
            return LLMResponse(**{**d, "cached": True})
        r = self.inner.chat(messages, name=name, max_tokens=max_tokens)
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({**r.__dict__, "cached": False}, indent=1), encoding="utf-8", newline="\n")
        return r


def get_llm(kind: str | None = None, cache: bool = True) -> LLMClient:
    """kind: 'remote' / 'gateway' (endpoint), 'mock' (offline), or None -> $AIMKG_LLM (default 'remote')."""
    kind = kind or os.getenv("AIMKG_LLM", "remote")
    if kind == "mock":
        return MockLLM()
    if kind not in ("remote", "gateway"):
        raise LLMNotConfigured(f"unknown LLM kind {kind!r}")
    llm = GatewayLLM.from_env()
    return CachedLLM(llm, ROOT / "data" / "ingest" / "llm-cache") if cache else llm


def llm_status() -> dict:
    load_env()
    missing = [k for k in REQUIRED_ENV if not os.getenv(k)]
    return {"configured": len(missing) == 0,
            "missing": missing,
            "model": os.getenv("LLM_MODEL_NAME"), "endpoint": os.getenv("LLM_ENDPOINT")}
