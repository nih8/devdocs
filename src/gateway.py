"""Single gateway for all LLM calls and query logging.

Milestone 1: single Groq chat-completions call with timeout and JSONL logging.
Retries, backoff, fallback, routing, and exact-match caching are added in Milestone 4.
"""

from __future__ import annotations

import json
import time
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import httpx

from src import config
from src.schemas import QueryLogRecord, RetrievalMode, RouteType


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


class GatewayError(RuntimeError):
    """Raised when an LLM request fails (missing key, HTTP error, timeout, etc.)."""


def _extract_usage(data: dict[str, Any]) -> tuple[int, int, int]:
    """Return ``(input_tokens, output_tokens, cached_input_tokens)`` from API JSON."""
    usage = data.get("usage") or {}
    prompt_tokens = int(usage.get("prompt_tokens") or 0)
    completion_tokens = int(usage.get("completion_tokens") or 0)
    details = usage.get("prompt_tokens_details") or {}
    cached_tokens = int(details.get("cached_tokens") or 0)
    return prompt_tokens, completion_tokens, cached_tokens


def call_llm(
    messages: list[dict[str, str]],
    model: str | None = None,
    max_tokens: int | None = None,
    temperature: float = 0.0,
    json_mode: bool = True,
    route: RouteType = "small",
    timeout: float | None = None,
    client: httpx.Client | None = None,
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
    """
    target_model = model or config.SMALL_MODEL
    api_key = config.get_groq_api_key()
    if not api_key:
        raise GatewayError(
            "GROQ_API_KEY is not set. Copy .env.example to .env and add your key."
        )

    payload: dict[str, Any] = {
        "model": target_model,
        "messages": messages,
        "max_tokens": max_tokens or config.MAX_OUTPUT_TOKENS,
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

    start = time.perf_counter()
    try:
        if client is not None:
            resp = client.post(url, headers=headers, json=payload, timeout=req_timeout)
        else:
            with httpx.Client(timeout=req_timeout) as tmp_client:
                resp = tmp_client.post(url, headers=headers, json=payload)
    except httpx.TimeoutException as exc:
        elapsed = int((time.perf_counter() - start) * 1000)
        raise GatewayError(f"LLM request timed out after {elapsed}ms") from exc
    except httpx.HTTPError as exc:
        raise GatewayError(f"LLM HTTP transport error: {exc}") from exc

    latency_ms = int((time.perf_counter() - start) * 1000)
    if resp.status_code >= 400:
        detail = resp.text[:300].strip()
        raise GatewayError(f"Groq API error HTTP {resp.status_code}: {detail}")

    data = resp.json()
    choices = data.get("choices") or []
    if not choices:
        raise GatewayError("Groq API returned no choices.")
    content = (choices[0].get("message") or {}).get("content") or ""

    prompt_tokens, completion_tokens, cached_tokens = _extract_usage(data)
    uncached_input = max(0, prompt_tokens - cached_tokens)
    est_cost = config.estimate_cost_usd(
        target_model,
        input_tokens=uncached_input,
        output_tokens=completion_tokens,
        cache_read_tokens=cached_tokens,
    )

    return LLMResponse(
        content=content,
        model=target_model,
        route=route,
        input_tokens=prompt_tokens,
        output_tokens=completion_tokens,
        cached_input_tokens=cached_tokens,
        est_cost_usd=est_cost,
        latency_ms=latency_ms,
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
        question_redacted=question,  # PII redaction wired in Milestone 5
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
