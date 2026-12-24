"""Compare LLM judge groundedness verdicts against human labels.

Usage:
    python -m evals.calibrate_judge --input data/judge_calibration.json
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any


def compute_agreement(records: list[dict[str, Any]]) -> dict[str, Any]:
    """Compute agreement rate and confusion matrix over records with human labels."""
    labeled = [r for r in records if isinstance(r.get("human_grounded"), bool)]
    if not labeled:
        return {
            "total_labeled": 0,
            "agreement_rate": None,
            "matches": 0,
            "tp": 0,
            "tn": 0,
            "fp": 0,
            "fn": 0,
            "disagreements": [],
        }

    tp = tn = fp = fn = 0
    disagreements: list[dict[str, Any]] = []
    for r in labeled:
        j = bool(r["judge_grounded"])
        h = bool(r["human_grounded"])
        if j and h:
            tp += 1
        elif not j and not h:
            tn += 1
        elif j and not h:
            fp += 1
            disagreements.append(r)
        else:
            fn += 1
            disagreements.append(r)

    matches = tp + tn
    return {
        "total_labeled": len(labeled),
        "matches": matches,
        "agreement_rate": matches / len(labeled),
        "tp": tp,
        "tn": tn,
        "fp": fp,
        "fn": fn,
        "disagreements": disagreements,
    }


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Compare LLM judge verdicts against human groundedness labels."
    )
    parser.add_argument(
        "--input",
        type=Path,
        default=Path("data/judge_calibration.json"),
        help="Path to calibration JSON file containing human_grounded labels.",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    if not args.input.is_file():
        print(f"Error: calibration file not found: {args.input}", file=sys.stderr)
        return 1

    raw = json.loads(args.input.read_text(encoding="utf-8"))
    records = raw["items"] if isinstance(raw, dict) and "items" in raw else raw
    stats = compute_agreement(records)

    if stats["total_labeled"] == 0:
        print(
            f"No labeled records found in {args.input}. "
            "Fill in 'human_grounded': true/false (NEEDS HUMAN REVIEW) and re-run."
        )
        return 0

    pct = stats["agreement_rate"] * 100.0
    print(f"Judge calibration ({args.input}):")
    print(f"  Labeled examples: {stats['total_labeled']}")
    print(f"  Agreement:        {stats['matches']}/{stats['total_labeled']} ({pct:.1f}%)")
    print(
        f"  Confusion matrix: TP={stats['tp']} TN={stats['tn']} "
        f"FP={stats['fp']} FN={stats['fn']}"
    )
    if stats["disagreements"]:
        print("\nDisagreements:")
        for d in stats["disagreements"]:
            print(
                f"  - [{d.get('id', '?')}] judge={d['judge_grounded']} "
                f"human={d['human_grounded']} | Q: {d.get('question', '')[:80]}"
            )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
