"""Single gateway for all LLM calls and query logging.

Milestone 4: httpx Groq chat-completions call with retries, exponential backoff
+ jitter, fallback model, fault injection, optional exact-match caching, and
JSONL logging.
"""

from __future__ import annotations

import hashlib
import json
import os
import random
import time
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import httpx

from src import config
from src.schemas import QueryLogRecord, RetrievalMode, RouteType
from src.security import redact_pii

_RETRYABLE_STATUS_CODES = {429, 500, 502, 503, 504}


@dataclass
class LLMResponse:
    """Parsed result and usage accounting from a single gateway call."""

    content: str
    model: str
    route: RouteType
    input_tokens: int
    output_tokens: int
    cached_input_tokens: int
    est_cost_usd: float
    latency_ms: int
    retries: int = 0
    error: str | None = None
    used_fallback: bool = False
    cache_hit: bool = False


class GatewayError(RuntimeError):
    """Raised when an LLM request fails (missing key, HTTP error, timeout, etc.)."""


class _RetryableGatewayError(GatewayError):
    """Internal error class for transient failures eligible for retry."""


def _extract_usage(data: dict[str, Any]) -> tuple[int, int, int]:
    """Return ``(input_tokens, output_tokens, cached_input_tokens)`` from API JSON."""
    usage = data.get("usage") or {}
    prompt_tokens = int(usage.get("prompt_tokens") or 0)
    completion_tokens = int(usage.get("completion_tokens") or 0)
    details = usage.get("prompt_tokens_details") or {}
    cached_tokens = int(details.get("cached_tokens") or 0)
    return prompt_tokens, completion_tokens, cached_tokens


def _maybe_inject_fault(attempt: int) -> None:
    """Optional fault injection controlled by environment variables."""
    gw_fault = (os.getenv("GATEWAY_FAULT") or "").strip().lower()
    if gw_fault == "timeout":
        raise _RetryableGatewayError("Simulated fault: LLM request timed out (GATEWAY_FAULT=timeout)")
    if gw_fault in {"503", "429", "500"}:
        raise _RetryableGatewayError(f"Simulated fault: HTTP {gw_fault} (GATEWAY_FAULT={gw_fault})")

    fail_first = int(os.getenv("DEVDOCS_INJECT_FAIL_FIRST", "0") or 0)
    if fail_first > 0 and attempt < fail_first:
        raise _RetryableGatewayError(
            f"Injected transient fault (attempt {attempt + 1}/{fail_first})"
        )

    fail_rate = float(os.getenv("DEVDOCS_INJECT_FAIL_RATE", "0") or 0.0)
    if fail_rate > 0.0 and random.random() < fail_rate:
        raise _RetryableGatewayError(f"Injected random fault (rate={fail_rate})")


def _cache_key(
    *,
    model: str,
    messages: list[dict[str, str]],
    max_tokens: int,
    temperature: float,
    json_mode: bool,
) -> str:
    blob = json.dumps(
        {
            "model": model,
            "messages": messages,
            "max_tokens": max_tokens,
            "temperature": temperature,
            "json_mode": json_mode,
        },
        sort_keys=True,
        ensure_ascii=False,
    ).encode("utf-8")
    return hashlib.sha256(blob).hexdigest()


def _cache_path(key: str) -> Path:
    cache_dir = Path(getattr(config, "LLM_CACHE_DIR", "data/llm_cache"))
    return cache_dir / f"{key}.json"


def _send_once(
    *,
    url: str,
    headers: dict[str, str],
    payload: dict[str, Any],
    req_timeout: float,
    client: httpx.Client | None,
) -> dict[str, Any]:
    """Send a single HTTP POST and return parsed JSON, classifying retryable errors."""
    try:
        if client is not None:
            resp = client.post(url, headers=headers, json=payload, timeout=req_timeout)
        else:
            with httpx.Client(timeout=req_timeout) as tmp_client:
                resp = tmp_client.post(url, headers=headers, json=payload)
    except httpx.TimeoutException as exc:
        raise _RetryableGatewayError(f"LLM request timed out: {exc}") from exc
    except httpx.HTTPError as exc:
        raise _RetryableGatewayError(f"LLM HTTP transport error: {exc}") from exc

    if resp.status_code >= 400:
        detail = resp.text[:300].strip()
        msg = f"Groq API error HTTP {resp.status_code}: {detail}"
        if resp.status_code in _RETRYABLE_STATUS_CODES:
            raise _RetryableGatewayError(msg)
        raise GatewayError(msg)

    data = resp.json()
    choices = data.get("choices") or []
    if not choices:
        raise _RetryableGatewayError("Groq API returned no choices.")
    return data


def _call_with_retries(
    *,
    url: str,
    headers: dict[str, str],
    payload: dict[str, Any],
    req_timeout: float,
    client: httpx.Client | None,
    max_retries: int,
    base_delay: float,
    max_delay: float,
) -> tuple[dict[str, Any], int]:
    """Retry transient failures with exponential backoff and jitter."""
    last_exc: Exception | None = None
    for attempt in range(max_retries + 1):
        try:
            _maybe_inject_fault(attempt)
            data = _send_once(
                url=url,
                headers=headers,
                payload=payload,
                req_timeout=req_timeout,
                client=client,
            )
            return data, attempt
        except _RetryableGatewayError as exc:
            last_exc = exc
            if attempt >= max_retries:
                raise
            delay = min(max_delay, base_delay * (2**attempt))
            jitter = random.uniform(0.0, delay * 0.25)
            time.sleep(delay + jitter)
    assert last_exc is not None
    raise last_exc


def call_llm(
    messages: list[dict[str, str]],
    model: str | None = None,
    max_tokens: int | None = None,
    temperature: float = 0.0,
    json_mode: bool = True,
    route: RouteType = "small",
    timeout: float | None = None,
    client: httpx.Client | None = None,
    *,
    max_retries: int = 3,
    base_delay: float = 0.5,
    max_delay: float = 8.0,
    fallback_model: str | None = None,
    use_cache: bool | None = None,
) -> LLMResponse:
    """Send a chat completion request to Groq's OpenAI-compatible endpoint.

    Args:
        messages: List of ``{"role": ..., "content": ...}`` dicts.
        model: Model ID override (defaults to ``config.SMALL_MODEL``).
        max_tokens: Output token cap (defaults to ``config.MAX_OUTPUT_TOKENS``).
        temperature: Sampling temperature (0.0 for deterministic answers).
        json_mode: Request JSON object output when supported by the endpoint.
        route: Routing label recorded in the response and logs.
        timeout: Per-request timeout in seconds.
        client: Optional pre-configured ``httpx.Client`` (used by tests).
        max_retries: Number of retries for transient errors before fallback.
        base_delay: Initial backoff delay in seconds.
        max_delay: Maximum backoff delay in seconds.
        fallback_model: Optional fallback model ID if primary exhausts retries.
        use_cache: Enable exact-match disk cache (defaults to env DEVDOCS_GATEWAY_CACHE=1).
    """
    target_model = model or config.SMALL_MODEL
    eff_max_tokens = max_tokens or config.MAX_OUTPUT_TOKENS
    # Token budget guard
    max_input_tokens = int(getattr(config, "MAX_INPUT_TOKENS", 12000))
    if _estimate_tokens(messages) > max_input_tokens:
        raise GatewayError(
            f"Input exceeds token budget ({_estimate_tokens(messages)} > {max_input_tokens})."
        )

    # Optional routing when caller passes route="auto" or model is None and env enables routing
    if model is None and (os.getenv("DEVDOCS_ROUTING", "0") == "1" or route == "auto"):
        route, target_model = select_route(messages)
    cache_enabled = (
        use_cache
        if use_cache is not None
        else os.getenv("DEVDOCS_GATEWAY_CACHE", "0") == "1"
    )

    if cache_enabled:
        ckey = _cache_key(
            model=target_model,
            messages=messages,
            max_tokens=eff_max_tokens,
            temperature=temperature,
            json_mode=json_mode,
        )
        cpath = _cache_path(ckey)
        if cpath.exists():
            cached = json.loads(cpath.read_text(encoding="utf-8"))
            return LLMResponse(
                content=cached["content"],
                model=cached["model"],
                route=route,
                input_tokens=cached["input_tokens"],
                output_tokens=cached["output_tokens"],
                cached_input_tokens=cached["cached_input_tokens"],
                est_cost_usd=0.0,
                latency_ms=0,
                retries=0,
                used_fallback=bool(cached.get("used_fallback", False)),
                cache_hit=True,
            )

    api_key = config.get_groq_api_key()
    if not api_key:
        raise GatewayError(
            "GROQ_API_KEY is not set. Copy .env.example to .env and add your key."
        )

    payload: dict[str, Any] = {
        "model": target_model,
        "messages": messages,
        "max_tokens": eff_max_tokens,
        "temperature": temperature,
    }
    if json_mode:
        payload["response_format"] = {"type": "json_object"}

    url = f"{config.GROQ_BASE_URL.rstrip('/')}/chat/completions"
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }
    req_timeout = timeout if timeout is not None else config.REQUEST_TIMEOUT_SECONDS
    fb_model = fallback_model or getattr(config, "FALLBACK_MODEL", None)

    start = time.perf_counter()
    used_fallback = False
    chosen_model = target_model
    retries = 0

    try:
        data, retries = _call_with_retries(
            url=url,
            headers=headers,
            payload=payload,
            req_timeout=req_timeout,
            client=client,
            max_retries=max_retries,
            base_delay=base_delay,
            max_delay=max_delay,
        )
    except _RetryableGatewayError:
        if not fb_model or fb_model == target_model:
            raise
        used_fallback = True
        chosen_model = fb_model
        fb_payload = dict(payload, model=fb_model)
        data, fb_retries = _call_with_retries(
            url=url,
            headers=headers,
            payload=fb_payload,
            req_timeout=req_timeout,
            client=client,
            max_retries=1,
            base_delay=base_delay,
            max_delay=max_delay,
        )
        retries = max_retries + fb_retries + 1

    latency_ms = int((time.perf_counter() - start) * 1000)
    choices = data.get("choices") or []
    content = (choices[0].get("message") or {}).get("content") or ""

    prompt_tokens, completion_tokens, cached_tokens = _extract_usage(data)
    uncached_input = max(0, prompt_tokens - cached_tokens)
    est_cost = config.estimate_cost_usd(
        chosen_model,
        input_tokens=uncached_input,
        output_tokens=completion_tokens,
        cache_read_tokens=cached_tokens,
    )

    if cache_enabled:
        cpath.parent.mkdir(parents=True, exist_ok=True)
        cpath.write_text(
            json.dumps(
                {
                    "content": content,
                    "model": chosen_model,
                    "input_tokens": prompt_tokens,
                    "output_tokens": completion_tokens,
                    "cached_input_tokens": cached_tokens,
                    "used_fallback": used_fallback,
                },
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )

    return LLMResponse(
        content=content,
        model=chosen_model,
        route=route,
        input_tokens=prompt_tokens,
        output_tokens=completion_tokens,
        cached_input_tokens=cached_tokens,
        est_cost_usd=est_cost,
        latency_ms=latency_ms,
        retries=retries,
        used_fallback=used_fallback,
    )


def new_query_id() -> str:
    """Return a new UUID4 query identifier."""
    return str(uuid.uuid4())


def write_query_log(
    *,
    query_id: str,
    question: str,
    version_filter: str,
    retrieval_mode: RetrievalMode,
    top_chunk_ids: list[str],
    model: str,
    route: RouteType,
    input_tokens: int,
    output_tokens: int,
    cached_input_tokens: int,
    est_cost_usd: float,
    latency_ms_total: int,
    retries: int,
    answerable: bool,
    error: str | None = None,
    log_path: Path | None = None,
) -> QueryLogRecord:
    """Append one JSON-lines query log entry and return the record."""
    record = QueryLogRecord(
        ts=datetime.now(timezone.utc).isoformat(),
        query_id=query_id,
        question_redacted=redact_pii(question),  # PII redaction wired in Milestone 5
        version_filter=version_filter,
        retrieval_mode=retrieval_mode,
        top_chunk_ids=top_chunk_ids,
        model=model,
        route=route,
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        cached_input_tokens=cached_input_tokens,
        est_cost_usd=est_cost_usd,
        latency_ms_total=latency_ms_total,
        retries=retries,
        answerable=answerable,
        prompt_version=config.PROMPT_VERSION,
        error=error,
    )
    target = log_path or config.QUERY_LOG_PATH
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(record.model_dump()) + "\n")
    return record

def _estimate_tokens(messages: list[dict[str, str]]) -> int:
    """Rough token estimate (~4 chars/token) for budget enforcement."""
    total_chars = sum(len(m.get("content", "")) for m in messages)
    return max(1, total_chars // 4)


def select_route(messages: list[dict[str, str]]) -> tuple[RouteType, str]:
    """Route simple/short prompts to SMALL_MODEL and longer/complex ones to LARGE_MODEL."""
    large_model = getattr(config, "LARGE_MODEL", config.SMALL_MODEL)
    est_tokens = _estimate_tokens(messages)
    user_text = " ".join(m.get("content", "") for m in messages if m.get("role") == "user").lower()
    complex_markers = ("compare", "trade-off", "tradeoff", "migration", "breaking change", "difference between")
    if est_tokens > getattr(config, "ROUTE_LARGE_TOKEN_THRESHOLD", 2500) or any(
        k in user_text for k in complex_markers
    ):
        return "large", large_model
    return "small", config.SMALL_MODEL