"""Summarize cost, token usage, cache hits, retries, latency (p50/p95), and route distribution."""

from __future__ import annotations

import argparse
import json
import math
from collections import Counter, defaultdict
from pathlib import Path
from statistics import median


def _percentile(values: list[float], pct: float) -> str:
    if not values:
        return "—"
    s = sorted(values)
    idx = min(len(s) - 1, max(0, math.ceil((pct / 100.0) * len(s)) - 1))
    return f"{int(s[idx])}ms"


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Summarize cost, tokens, retries, latency (p50/p95), and route distribution."
    )
    parser.add_argument("paths", nargs="*", help="JSONL log files (defaults to logs/*.jsonl).")
    args = parser.parse_args()

    files = [Path(p) for p in args.paths] if args.paths else sorted(Path("logs").glob("*.jsonl"))
    if not files:
        print("No JSONL log files found. Pass a file path or run a query first.")
        return 1

    by_model: dict[str, list[dict]] = defaultdict(list)
    routes: Counter[str] = Counter()
    all_lats: list[float] = []
    total_cost = 0.0
    total_in = 0
    total_out = 0
    total_cached = 0
    total_retries = 0
    errors = 0

    for fp in files:
        if not fp.exists():
            print(f"[skip] Missing file: {fp}")
            continue
        with fp.open("r", encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                rec = json.loads(line)
                model = rec.get("model") or "unknown"
                by_model[model].append(rec)
                routes[rec.get("route") or "unknown"] += 1
                if rec.get("latency_ms_total") is not None:
                    all_lats.append(float(rec["latency_ms_total"]))
                total_cost += float(rec.get("est_cost_usd", 0.0) or 0.0)
                total_in += int(rec.get("input_tokens", 0) or 0)
                total_out += int(rec.get("output_tokens", 0) or 0)
                total_cached += int(rec.get("cached_input_tokens", 0) or 0)
                total_retries += int(rec.get("retries", 0) or 0)
                if rec.get("error"):
                    errors += 1

    total_calls = sum(len(rows) for rows in by_model.values())

    print(
        "\n| Model | Calls | Input tok | Output tok | Cached tok | Retries | Total cost | Avg cost | p50 | p95 |"
    )
    print("|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
    for model, rows in sorted(by_model.items()):
        n = len(rows)
        m_in = sum(int(r.get("input_tokens", 0) or 0) for r in rows)
        m_out = sum(int(r.get("output_tokens", 0) or 0) for r in rows)
        m_cached = sum(int(r.get("cached_input_tokens", 0) or 0) for r in rows)
        m_retries = sum(int(r.get("retries", 0) or 0) for r in rows)
        m_cost = sum(float(r.get("est_cost_usd", 0.0) or 0.0) for r in rows)
        lats = [float(r.get("latency_ms_total", 0) or 0) for r in rows if r.get("latency_ms_total") is not None]
        p50 = f"{int(median(lats))}ms" if lats else "—"
        p95 = _percentile(lats, 95)
        print(
            f"| {model} | {n} | {m_in} | {m_out} | {m_cached} | {m_retries} | ${m_cost:.6f} | ${m_cost / n:.6f} | {p50} | {p95} |"
        )

    cache_pct = (100.0 * total_cached / total_in) if total_in else 0.0
    print(
        f"\nTotal: {total_calls} calls | ${total_cost:.6f} "
        f"(${(total_cost / total_calls) if total_calls else 0.0:.6f}/query) | "
        f"{total_in}in / {total_out}out (cached={total_cached}, {cache_pct:.1f}%) | "
        f"p50={_percentile(all_lats, 50)} p95={_percentile(all_lats, 95)} | "
        f"Retries: {total_retries} | Errors: {errors}"
    )

    print("\nRoute distribution:")
    for route_name, count in routes.most_common():
        pct = (100.0 * count / total_calls) if total_calls else 0.0
        print(f"  - {route_name}: {count} ({pct:.1f}%)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())