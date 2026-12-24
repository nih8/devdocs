"""LLM-as-judge for groundedness evaluation (narrow binary rubric)."""

from __future__ import annotations

import json
import re
from typing import Callable

from src import config
from src.gateway import LLMResponse, call_llm
from src.schemas import Chunk, JudgeVerdict

JUDGE_SYSTEM_PROMPT = """You are a strict groundedness evaluator for a documentation QA system.
Rubric: Is every factual claim in the answer supported by the provided sources? Ignore style. Fail the answer if any claim is not supported.
Return ONLY valid JSON: {"grounded": bool, "unsupported_claims": [string]}"""

_CODE_FENCE_RE = re.compile(r"^```(?:json)?\s*|\s*```$", re.IGNORECASE)


def build_judge_prompt(
    question: str,
    cited_chunks: list[Chunk],
    answer: str,
) -> list[dict[str, str]]:
    """Build judge messages with stable rubric first and answer last."""
    sources_parts = [
        f"[{idx}] ({c.heading_path}, version {c.version})\n{c.text}"
        for idx, c in enumerate(cited_chunks, start=1)
    ]
    sources_text = "\n\n".join(sources_parts)
    user_content = (
        f"Sources:\n{sources_text}\n\n"
        f"Question: {question}\n\n"
        f"Answer to evaluate:\n{answer}"
    )
    return [
        {"role": "system", "content": JUDGE_SYSTEM_PROMPT},
        {"role": "user", "content": user_content},
    ]


def parse_judge_verdict(raw: str) -> JudgeVerdict:
    """Parse raw LLM JSON output into a validated ``JudgeVerdict``."""
    cleaned = _CODE_FENCE_RE.sub("", raw.strip()).strip()
    data = json.loads(cleaned)
    if not isinstance(data, dict):
        raise ValueError("Judge output must be a JSON object.")
    return JudgeVerdict.model_validate(data)


def judge_groundedness(
    question: str,
    cited_chunks: list[Chunk],
    answer: str,
    *,
    llm_fn: Callable[..., LLMResponse] | None = None,
) -> tuple[JudgeVerdict, LLMResponse | None]:
    """Judge whether every factual claim in ``answer`` is supported by ``cited_chunks``."""
    if not cited_chunks:
        return (
            JudgeVerdict(
                grounded=False,
                unsupported_claims=["Answer provided without any cited source chunks."],
            ),
            None,
        )

    messages = build_judge_prompt(question, cited_chunks, answer)
    invoke_llm = llm_fn or call_llm
    import time as _time

    resp = None
    for attempt in range(4):
        try:
            resp = invoke_llm(
                messages=messages,
                model=config.JUDGE_MODEL,
                max_tokens=1200,
                temperature=0.0,
                json_mode=True,
                route="escalated",
            )
            break
        except Exception as exc:
            if "429" in str(exc) and attempt < 3:
                _time.sleep(15.0 * (attempt + 1))
                continue
            resp = invoke_llm(
                messages=messages,
                model=config.JUDGE_MODEL,
                max_tokens=1500,
                temperature=0.0,
                json_mode=False,
                route="escalated",
            )
            break
    assert resp is not None

    try:
        return parse_judge_verdict(resp.content), resp
    except (json.JSONDecodeError, ValueError):
        repair_messages = messages + [
            {"role": "assistant", "content": resp.content},
            {
                "role": "user",
                "content": (
                    "Return ONLY valid JSON: "
                    '{"grounded": bool, "unsupported_claims": [string]}'
                ),
            },
        ]
        repair_resp = invoke_llm(
            messages=repair_messages,
            model=config.JUDGE_MODEL,
            max_tokens=300,
            temperature=0.0,
            json_mode=True,
            route="escalated",
        )
        verdict = parse_judge_verdict(repair_resp.content)
        combined = LLMResponse(
            content=repair_resp.content,
            model=repair_resp.model,
            route=repair_resp.route,
            input_tokens=resp.input_tokens + repair_resp.input_tokens,
            output_tokens=resp.output_tokens + repair_resp.output_tokens,
            cached_input_tokens=resp.cached_input_tokens + repair_resp.cached_input_tokens,
            est_cost_usd=round(resp.est_cost_usd + repair_resp.est_cost_usd, 8),
            latency_ms=resp.latency_ms + repair_resp.latency_ms,
            retries=1,
        )
        return verdict, combined
