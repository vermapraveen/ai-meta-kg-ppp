import json

import httpx
import pytest

from aimkg import llm as llm_mod
from aimkg.llm import CachedLLM, GatewayLLM, LLMNotConfigured, MockLLM, load_env


def _gateway(handler):
    g = GatewayLLM("cid", "secret", "https://gw.example/v1", "openai/test-model", token_url="https://tok.example/t")
    g._http = httpx.Client(transport=httpx.MockTransport(handler))
    return g


def test_gateway_gets_token_once_strips_provider_prefix_and_reports_usage():
    seen = {"token": 0, "models": []}

    def handler(request: httpx.Request):
        if request.url.host == "tok.example":
            seen["token"] += 1
            assert request.headers["authorization"].startswith("Basic ")
            return httpx.Response(200, json={"access_token": "T", "expires_in": 3600})
        assert request.headers["authorization"] == "Bearer T"
        seen["models"].append(json.loads(request.content)["model"])
        return httpx.Response(200, json={"model": "test-model", "choices": [{"message": {"content": " hi "}}],
                                         "usage": {"prompt_tokens": 7, "completion_tokens": 1}})

    g = _gateway(handler)
    r1 = g.chat([{"role": "user", "content": "x"}], name="t")
    g.chat([{"role": "user", "content": "y"}], name="t")
    assert r1.text == "hi" and r1.prompt_tokens == 7
    assert seen["token"] == 1 and seen["models"] == ["test-model", "test-model"]


def test_gateway_refreshes_token_on_401():
    tokens = iter(["OLD", "NEW"])
    calls = []

    def handler(request):
        if request.url.host == "tok.example":
            return httpx.Response(200, json={"access_token": next(tokens), "expires_in": 3600})
        calls.append(request.headers["authorization"])
        if request.headers["authorization"] == "Bearer OLD":
            return httpx.Response(401)
        return httpx.Response(200, json={"choices": [{"message": {"content": "ok"}}]})

    assert _gateway(handler).chat([{"role": "user", "content": "x"}], name="t").text == "ok"
    assert calls == ["Bearer OLD", "Bearer NEW"]


def test_missing_configuration_is_reported_without_values(monkeypatch, tmp_path):
    for k in llm_mod.REQUIRED_ENV:
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("AIMKG_ENV_FILE", str(tmp_path / "absent.env"))
    with pytest.raises(LLMNotConfigured, match="LLM_CLIENT_ID"):
        GatewayLLM.from_env()


def test_load_env_does_not_override_existing(monkeypatch, tmp_path):
    env = tmp_path / ".env"
    env.write_text('# c\nAIMKG_T1="a"\nexport AIMKG_T2=b\nAIMKG_T3=c\n', encoding="utf-8")
    monkeypatch.setenv("AIMKG_T3", "keep")
    monkeypatch.delenv("AIMKG_T1", raising=False)
    monkeypatch.delenv("AIMKG_T2", raising=False)
    assert sorted(load_env(env)) == ["AIMKG_T1", "AIMKG_T2"]
    import os
    assert os.environ["AIMKG_T1"] == "a" and os.environ["AIMKG_T3"] == "keep"


def test_cache_replays_identical_calls(tmp_path):
    inner = MockLLM(default=lambda m: f"n={len(inner.calls)}")
    cached = CachedLLM(inner, tmp_path)
    a = cached.chat([{"role": "user", "content": "q"}], name="x")
    b = cached.chat([{"role": "user", "content": "q"}], name="x")
    c = cached.chat([{"role": "user", "content": "other"}], name="x")
    assert a.text == b.text and b.cached and not a.cached and len(inner.calls) == 2 and c.text != a.text
