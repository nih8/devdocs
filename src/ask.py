"""CLI entry point for asking questions about the indexed FastAPI docs.

Usage:
    python -m src.ask "How do I declare an optional query parameter?"
    python -m src.ask "question" --version 0.99.1 --mode vector --show-sources
    python -m src.ask "question" --json
"""

from __future__ import annotations

import argparse
import json
import logging
import os

os.environ.setdefault("HF_HUB_DISABLE_PROGRESS_BARS", "1")
logging.getLogger("huggingface_hub").setLevel(logging.ERROR)
logging.getLogger("transformers").setLevel(logging.ERROR)

from src import config
from src.answer import answer_question


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Ask a version-aware question against the FastAPI documentation."
    )
    parser.add_argument("question", help="Question to answer.")
    parser.add_argument(
        "--version",
        default=config.DEFAULT_VERSION,
        help=f"Docs version tag or 'latest' (default: {config.DEFAULT_VERSION}).",
    )
    parser.add_argument(
        "--mode",
        choices=["vector", "hybrid", "hybrid_rerank"],
        default=config.DEFAULT_RETRIEVAL_MODE,
        help=f"Retrieval mode (default: {config.DEFAULT_RETRIEVAL_MODE}).",
    )
    parser.add_argument(
        "--show-sources",
        action="store_true",
        help="Print retrieved source snippets and similarity scores.",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        dest="as_json",
        help="Output the full result as JSON.",
    )
    return parser.parse_args(argv)


def format_answer(result, *, mode: str, show_sources: bool = False) -> str:
    """Format an answer_question() result for readable terminal output."""
    lines: list[str] = []

    # Answer
    lines.append(f"\n── Answer ({result.version} · {mode}) ─────────────────────────")
    answer = (result.answer or "").strip()
    lines.append(answer if answer else "(No answer generated.)")

    # Citations
    if result.citations:
        lines.append("\n── Citations ────────────────────────────────────────")
        for idx, chunk in zip(result.citations, result.cited_chunks):
            url_part = f" — {chunk.url}" if chunk.url else ""
            lines.append(f"  [{idx}] {chunk.heading_path}{url_part}")

    if result.invalid_citations:
        lines.append(f"\nWarning: dropped invalid citation(s): {result.invalid_citations}")

    # Optional retrieved sources
    if show_sources and result.retrieved:
        lines.append("\n── Retrieved Sources ────────────────────────────────")
        for idx, item in enumerate(result.retrieved, start=1):
            c = item.chunk
            snippet = c.text.replace("\n", " ")[:220]
            lines.append(f"  [{idx}] score={item.score:.4f} ({item.source}) {c.chunk_id}")
            lines.append(f"      {snippet}...")

    # Stats footer
    stats = [
        f"model: {result.model}",
        f"route: {result.route}",
        f"tokens: {result.input_tokens}in/{result.output_tokens}out (cached={result.cached_input_tokens})",
        f"cost: ${result.est_cost_usd:.6f}",
        f"latency: {result.latency_ms_total}ms",
    ]
    if result.abstained_before_llm:
        stats.append("status: ABSTAINED (before LLM)")

    lines.append("\n── Stats ────────────────────────────────────────────")
    lines.append("  " + " | ".join(stats))
    lines.append("")

    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    result = answer_question(
        question=args.question,
        version=args.version,
        mode=args.mode,
    )

    if args.as_json:
        print(json.dumps(result.model_dump(), indent=2))
        return 1 if result.error else 0

    print(format_answer(result, mode=args.mode, show_sources=args.show_sources))
    return 1 if result.error else 0


if __name__ == "__main__":
    raise SystemExit(main())