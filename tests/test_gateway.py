from __future__ import annotations

import json
from pathlib import Path

import httpx
import pytest

from src import config, gateway


def _ok_body(text: str = '{"answer": "ok"}') -> dict:
    return {
        "choices": [{"message": {"content": text}}],
        "usage": {
            "prompt_tokens": 100,
            "completion_tokens": 20,
            "prompt_tokens_details": {"cached_tokens": 10},
        },
    }


def test_retries_on_503_then_succeeds(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(config, "get_groq_api_key", lambda: "test-key")
    calls = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        if calls["n"] < 3:
            return httpx.Response(503, text="service unavailable")
        return httpx.Response(200, json=_ok_body())

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        resp = gateway.call_llm(
            messages=[{"role": "user", "content": "hi"}],
            client=client,
            max_retries=3,
            base_delay=0.0,
            use_cache=False,
        )

    assert calls["n"] == 3
    assert resp.retries == 2
    assert resp.used_fallback is False
    assert resp.cached_input_tokens == 10


def test_fallback_model_used_when_primary_exhausts_retries(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(config, "get_groq_api_key", lambda: "test-key")
    seen_models: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode("utf-8"))
        seen_models.append(body["model"])
        if body["model"] == "primary-model":
            return httpx.Response(429, text="rate limited")
        return httpx.Response(200, json=_ok_body())

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        resp = gateway.call_llm(
            messages=[{"role": "user", "content": "hi"}],
            model="primary-model",
            fallback_model="fallback-model",
            client=client,
            max_retries=1,
            base_delay=0.0,
            use_cache=False,
        )

    assert seen_models == ["primary-model", "primary-model", "fallback-model"]
    assert resp.model == "fallback-model"
    assert resp.used_fallback is True
    assert resp.retries == 2


def test_non_retryable_400_fails_fast(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(config, "get_groq_api_key", lambda: "test-key")
    calls = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        return httpx.Response(400, text="bad request")

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        with pytest.raises(gateway.GatewayError, match="HTTP 400"):
            gateway.call_llm(
                messages=[{"role": "user", "content": "hi"}],
                client=client,
                max_retries=3,
                base_delay=0.0,
                use_cache=False,
            )

    assert calls["n"] == 1


def test_exact_match_cache_hit(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(config, "get_groq_api_key", lambda: "test-key")
    monkeypatch.setattr(config, "LLM_CACHE_DIR", str(tmp_path), raising=False)
    calls = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        return httpx.Response(200, json=_ok_body('{"answer": "cached"}'))

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        first = gateway.call_llm(
            messages=[{"role": "user", "content": "same prompt"}],
            client=client,
            use_cache=True,
        )
        second = gateway.call_llm(
            messages=[{"role": "user", "content": "same prompt"}],
            client=client,
            use_cache=True,
        )

    assert calls["n"] == 1
    assert first.cache_hit is False
    assert second.cache_hit is True
    assert second.est_cost_usd == 0.0
    assert second.content == first.content

def test_simulated_timeout_returns_clean_error(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(config, "get_groq_api_key", lambda: "test-key")
    monkeypatch.setenv("GATEWAY_FAULT", "timeout")

    with pytest.raises(gateway.GatewayError, match="GATEWAY_FAULT=timeout"):
        gateway.call_llm(
            messages=[{"role": "user", "content": "hi"}],
            max_retries=1,
            base_delay=0.0,
            fallback_model=None,
            use_cache=False,
        )
