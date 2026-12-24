"""Evaluation harness with disk caching and exact metrics from Section 8.

Usage:
    python -m evals.run_evals --mode vector
    python -m evals.run_evals --mode vector --held-out
    python -m evals.run_evals --mode vector --save-results --label "M2 baseline (vector)"
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import statistics
import sys
import time
from pathlib import Path
from typing import Any, Callable

from evals.judge import judge_groundedness
from src import config
from src.answer import answer_question
from src.retrieve import retrieve
from src.schemas import FinalAnswer, GoldenRecord, JudgeVerdict, RetrievalMode, Retrieved


def _cache_key(*parts: str) -> str:
    joined = "||".join(parts)
    return hashlib.sha256(joined.encode("utf-8")).hexdigest()[:24]


def _load_json_cache(path: Path) -> dict[str, Any] | None:
    if not path.is_file():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def _save_json_cache(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2), encoding="utf-8")


def recall_at_k(expected_ids: list[str], retrieved_ids: list[str], k: int) -> float:
    """Return 1.0 if at least one expected chunk ID appears in top-k, else 0.0."""
    if not expected_ids:
        return 0.0
    expected = set(expected_ids)
    return 1.0 if any(cid in expected for cid in retrieved_ids[:k]) else 0.0


def reciprocal_rank(expected_ids: list[str], retrieved_ids: list[str]) -> float:
    """Return 1/rank of the first expected chunk (1-based), or 0.0 if absent."""
    if not expected_ids:
        return 0.0
    expected = set(expected_ids)
    for rank, cid in enumerate(retrieved_ids, start=1):
        if cid in expected:
            return 1.0 / rank
    return 0.0


def percentile(values: list[float], pct: float) -> float:
    """Linear-interpolated percentile (0–100)."""
    if not values:
        return 0.0
    if len(values) == 1:
        return values[0]
    ordered = sorted(values)
    pos = (pct / 100.0) * (len(ordered) - 1)
    low = math.floor(pos)
    high = math.ceil(pos)
    if low == high:
        return ordered[low]
    return ordered[low] + (ordered[high] - ordered[low]) * (pos - low)


def load_golden_set(
    path: Path | None = None,
    *,
    held_out: bool = False,
) -> list[GoldenRecord]:
    """Load golden records, excluding ``held_out`` by default (or selecting only them)."""
    target = path or config.GOLDEN_SET_PATH
    raw = json.loads(target.read_text(encoding="utf-8"))
    records = [GoldenRecord.model_validate(item) for item in raw]
    return [r for r in records if r.held_out == held_out]


def run_eval(
    records: list[GoldenRecord],
    *,
    mode: RetrievalMode = "vector",
    retrieval_k: int = 10,
    answer_k: int = config.FINAL_TOP_K,
    use_judge: bool = True,
    use_cache: bool = True,
    cache_dir: Path | None = None,
    retrieve_fn: Callable[..., list[Retrieved]] | None = None,
    answer_fn: Callable[..., FinalAnswer] | None = None,
    judge_fn: Callable[..., tuple[JudgeVerdict, Any]] | None = None,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Run retrieval, answering, and optional groundedness judging over ``records``."""
    eval_cache = cache_dir or config.EVAL_CACHE_DIR
    do_retrieve = retrieve_fn or retrieve
    do_answer = answer_fn or answer_question
    do_judge = judge_fn or judge_groundedness

    recall5_scores: list[float] = []
    recall10_scores: list[float] = []
    mrr_scores: list[float] = []
    unanswerable_total = 0
    unanswerable_abstained = 0
    answerable_total = 0
    answerable_abstained = 0
    grounded_total = 0
    grounded_pass = 0

    latencies_ms: list[float] = []
    total_cost_usd = 0.0
    total_input_tokens = 0
    total_output_tokens = 0
    total_cached_tokens = 0
    cache_hits = 0
    judge_cache_hits = 0
    errors = 0

    traces: list[dict[str, Any]] = []

    for rec in records:
        ans_key = _cache_key(rec.id, mode, config.PROMPT_VERSION, config.SMALL_MODEL)
        ans_cache_path = eval_cache / f"ans_{ans_key}.json"
        cached_ans = _load_json_cache(ans_cache_path) if use_cache else None

        if cached_ans is not None:
            cache_hits += 1
            retrieved_ids: list[str] = cached_ans["retrieved_ids"]
            final_ans = FinalAnswer.model_validate(cached_ans["final_answer"])
            run_cost = 0.0
            run_in = 0
            run_out = 0
            run_cached = 0
            run_latency = float(cached_ans.get("latency_ms", final_ans.latency_ms_total))
        else:
            retrieved = do_retrieve(
                rec.question, mode=mode, version=rec.version, top_k=retrieval_k
            )
            retrieved_ids = [r.chunk.chunk_id for r in retrieved]
            final_ans = do_answer(
                rec.question,
                version=rec.version,
                mode=mode,
                top_k=answer_k,
                retrieved_override=retrieved[:answer_k],
            )
            # Handle free-tier TPM rate limits cleanly during batch evals.
            for attempt in range(4):
                if not final_ans.error or "429" not in final_ans.error:
                    break
                time.sleep(15.0 * (attempt + 1))
                final_ans = do_answer(
                    rec.question,
                    version=rec.version,
                    mode=mode,
                    top_k=answer_k,
                    retrieved_override=retrieved[:answer_k],
                )
            run_cost = final_ans.est_cost_usd
            run_in = final_ans.input_tokens
            run_out = final_ans.output_tokens
            run_cached = final_ans.cached_input_tokens
            run_latency = float(final_ans.latency_ms_total)
            if use_cache and not final_ans.error:
                _save_json_cache(
                    ans_cache_path,
                    {
                        "question_id": rec.id,
                        "mode": mode,
                        "prompt_version": config.PROMPT_VERSION,
                        "model": config.SMALL_MODEL,
                        "retrieved_ids": retrieved_ids,
                        "latency_ms": run_latency,
                        "final_answer": final_ans.model_dump(),
                    },
                )

        if final_ans.error:
            errors += 1

        latencies_ms.append(run_latency)
        total_cost_usd += run_cost
        total_input_tokens += run_in
        total_output_tokens += run_out
        total_cached_tokens += run_cached

        verdict_data: dict[str, Any] | None = None
        if rec.answerable:
            answerable_total += 1
            recall5_scores.append(recall_at_k(rec.expected_chunk_ids, retrieved_ids, 5))
            recall10_scores.append(recall_at_k(rec.expected_chunk_ids, retrieved_ids, 10))
            mrr_scores.append(reciprocal_rank(rec.expected_chunk_ids, retrieved_ids))
            if not final_ans.answerable:
                answerable_abstained += 1
            elif use_judge:
                ans_hash = hashlib.sha256(final_ans.answer.encode("utf-8")).hexdigest()[:16]
                jkey = _cache_key(
                    rec.id, mode, config.PROMPT_VERSION, ans_hash, config.JUDGE_MODEL
                )
                jpath = eval_cache / f"judge_{jkey}.json"
                cached_j = _load_json_cache(jpath) if use_cache else None
                if cached_j is not None:
                    judge_cache_hits += 1
                    verdict = JudgeVerdict.model_validate(cached_j["verdict"])
                else:
                    verdict, jresp = do_judge(
                        rec.question, final_ans.cited_chunks, final_ans.answer
                    )
                    if jresp is not None:
                        total_cost_usd += jresp.est_cost_usd
                        total_input_tokens += jresp.input_tokens
                        total_output_tokens += jresp.output_tokens
                        total_cached_tokens += jresp.cached_input_tokens
                    if use_cache:
                        _save_json_cache(
                            jpath,
                            {
                                "question_id": rec.id,
                                "judge_model": config.JUDGE_MODEL,
                                "verdict": verdict.model_dump(),
                            },
                        )
                grounded_total += 1
                if verdict.grounded:
                    grounded_pass += 1
                verdict_data = verdict.model_dump()
        else:
            unanswerable_total += 1
            if not final_ans.answerable:
                unanswerable_abstained += 1

        traces.append(
            {
                "id": rec.id,
                "type": rec.type,
                "version": rec.version,
                "question": rec.question,
                "expected_chunk_ids": rec.expected_chunk_ids,
                "retrieved_ids": retrieved_ids,
                "answerable_expected": rec.answerable,
                "answerable_pred": final_ans.answerable,
                "abstained_before_llm": final_ans.abstained_before_llm,
                "answer": final_ans.answer,
                "citations": final_ans.citations,
                "cited_chunks": [c.model_dump() for c in final_ans.cited_chunks],
                "judge": verdict_data,
                "error": final_ans.error,
            }
        )

    n = len(records)
    metrics: dict[str, Any] = {
        "n_questions": n,
        "mode": mode,
        "model": config.SMALL_MODEL,
        "judge_model": config.JUDGE_MODEL if use_judge else None,
        "prompt_version": config.PROMPT_VERSION,
        "recall_at_5": statistics.mean(recall5_scores) if recall5_scores else 0.0,
        "recall_at_10": statistics.mean(recall10_scores) if recall10_scores else 0.0,
        "mrr": statistics.mean(mrr_scores) if mrr_scores else 0.0,
        "abstention_accuracy": (
            unanswerable_abstained / unanswerable_total if unanswerable_total else 0.0
        ),
        "false_abstain_rate": (
            answerable_abstained / answerable_total if answerable_total else 0.0
        ),
        "groundedness": (grounded_pass / grounded_total if grounded_total else None),
        "grounded_count": grounded_total,
        "grounded_pass": grounded_pass,
        "unanswerable_total": unanswerable_total,
        "answerable_total": answerable_total,
        "cost_per_query_usd": (total_cost_usd / n if n else 0.0),
        "total_cost_usd": total_cost_usd,
        "input_tokens": total_input_tokens,
        "output_tokens": total_output_tokens,
        "cached_input_tokens": total_cached_tokens,
        "p50_latency_ms": percentile(latencies_ms, 50),
        "p95_latency_ms": percentile(latencies_ms, 95),
        "cache_hits": cache_hits,
        "judge_cache_hits": judge_cache_hits,
        "cache_hit_rate": (cache_hits / n if n else 0.0),
        "errors": errors,
    }
    return metrics, traces


def _format_results_row(label: str, m: dict[str, Any]) -> str:
    g_str = f"{m['groundedness']:.3f}" if m["groundedness"] is not None else "—"
    return (
        f"| {label} | {m['recall_at_5']:.3f} | {m['mrr']:.3f} | {g_str} | "
        f"{m['abstention_accuracy']:.3f} | {m['false_abstain_rate']:.3f} | "
        f"${m['cost_per_query_usd']:.6f} | {m['p50_latency_ms']:.0f}ms |"
    )


def append_results_md(label: str, metrics: dict[str, Any], path: Path) -> None:
    """Create ``results.md`` header if absent, then append one measured row."""
    if not path.is_file():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            "# Evaluation Results\n\n"
            "All figures below come from real eval runs (`python -m evals.run_evals`).\n\n"
            "| Version | Recall@5 | MRR | Groundedness | Abstention acc. | False abstain | Cost/query | p50 latency |\n"
            "|---|---|---|---|---|---|---|---|\n",
            encoding="utf-8",
        )
    row = _format_results_row(label, metrics)
    with path.open("a", encoding="utf-8") as fh:
        fh.write(row + "\n")


def export_calibration_template(
    traces: list[dict[str, Any]], out_path: Path, limit: int = 30
) -> int:
    """Export answered examples for human groundedness labeling (NEEDS HUMAN REVIEW)."""
    candidates = [
        t for t in traces if t["answerable_pred"] and t["judge"] is not None
    ][:limit]
    items = [
        {
            "id": t["id"],
            "question": t["question"],
            "version": t["version"],
            "answer": t["answer"],
            "cited_sources": [
                {
                    "chunk_id": c["chunk_id"],
                    "heading_path": c["heading_path"],
                    "text": c["text"][:1000],
                }
                for c in t["cited_chunks"]
            ],
            "judge_grounded": t["judge"]["grounded"],
            "judge_unsupported_claims": t["judge"]["unsupported_claims"],
            "human_grounded": None,
        }
        for t in candidates
    ]
    payload = {
        "status": "NEEDS HUMAN REVIEW",
        "rubric": (
            "Is every factual claim in the answer supported by the provided sources? "
            "Ignore style. Set human_grounded to false if any claim is not supported."
        ),
        "items": items,
    }
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return len(items)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Run retrieval + answer + judge evaluation over data/golden_set.json."
    )
    parser.add_argument(
        "--mode",
        choices=["vector", "hybrid", "hybrid_rerank"],
        default="vector",
        help="Retrieval mode to evaluate.",
    )
    parser.add_argument(
        "--golden-set",
        type=Path,
        default=config.GOLDEN_SET_PATH,
        help="Path to golden set JSON file.",
    )
    parser.add_argument(
        "--held-out",
        action="store_true",
        help="Evaluate ONLY held-out questions (excluded by default).",
    )
    parser.add_argument(
        "--no-judge",
        action="store_true",
        help="Skip LLM-as-judge groundedness scoring.",
    )
    parser.add_argument(
        "--no-cache",
        action="store_true",
        help="Ignore and overwrite disk eval cache.",
    )
    parser.add_argument(
        "--save-results",
        action="store_true",
        help="Append this run's metrics row to evals/results.md.",
    )
    parser.add_argument(
        "--label",
        default="",
        help="Label for the Version column when using --save-results.",
    )
    parser.add_argument(
        "--export-calibration",
        type=Path,
        default=None,
        help="Export up to 30 judged answers to a human-review calibration JSON.",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    if not args.golden_set.is_file():
        print(f"Error: golden set not found at {args.golden_set}", file=sys.stderr)
        return 1

    records = load_golden_set(args.golden_set, held_out=args.held_out)
    split_name = "held-out" if args.held_out else "dev (non-held-out)"
    print(f"[eval] Running mode={args.mode} on {len(records)} {split_name} questions")
    print("[note] Remember: golden set starts as NEEDS HUMAN REVIEW until verified.")

    metrics, traces = run_eval(
        records,
        mode=args.mode,
        use_judge=not args.no_judge,
        use_cache=not args.no_cache,
    )

    label = args.label or f"{args.mode} ({split_name})"
    print("\n| Version | Recall@5 | MRR | Groundedness | Abstention acc. | False abstain | Cost/query | p50 latency |")
    print("|---|---|---|---|---|---|---|---|")
    print(_format_results_row(label, metrics))
    print(
        f"\nRecall@10: {metrics['recall_at_10']:.3f} | "
        f"p95 latency: {metrics['p95_latency_ms']:.0f}ms | "
        f"Grounded: {metrics['grounded_pass']}/{metrics['grounded_count']}"
    )
    print(
        f"Tokens: {metrics['input_tokens']}in / {metrics['output_tokens']}out "
        f"(cached={metrics['cached_input_tokens']}) | "
        f"Total cost: ${metrics['total_cost_usd']:.6f} | "
        f"Cache hits: {metrics['cache_hits']}/{metrics['n_questions']} "
        f"(judge hits: {metrics['judge_cache_hits']}) | "
        f"Errors: {metrics['errors']}"
    )

    if args.save_results:
        results_path = Path("evals/results.md")
        append_results_md(label, metrics, results_path)
        print(f"[saved] Appended row to {results_path}")

    if args.export_calibration is not None:
        count = export_calibration_template(traces, args.export_calibration, limit=30)
        print(
            f"[saved] Exported {count} items (NEEDS HUMAN REVIEW) to "
            f"{args.export_calibration}"
        )

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
