"""CLI entry point for asking questions about the indexed FastAPI docs.

Usage:
    python -m src.ask "How do I declare an optional query parameter?"
    python -m src.ask "question" --version 0.99.1 --mode vector --show-sources
    python -m src.ask "question" --json
"""

from __future__ import annotations

import argparse
import json
import sys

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

    print(f"\nAnswer (version {result.version}):")
    print(result.answer)

    if result.citations:
        print("\nCitations:")
        for idx, chunk in zip(result.citations, result.cited_chunks):
            url_part = f" — {chunk.url}" if chunk.url else ""
            print(f"  [{idx}] {chunk.heading_path}{url_part}")

    if result.invalid_citations:
        print(f"\nWarning: dropped invalid citation(s): {result.invalid_citations}")

    if args.show_sources and result.retrieved:
        print("\nRetrieved sources:")
        for idx, item in enumerate(result.retrieved, start=1):
            c = item.chunk
            snippet = c.text.replace("\n", " ")[:220]
            print(f"  [{idx}] score={item.score:.4f} ({item.source}) {c.chunk_id}")
            print(f"      {snippet}...")

    reason = " (abstained before LLM)" if result.abstained_before_llm else ""
    print(
        f"\n[model={result.model} | route={result.route} | "
        f"tokens={result.input_tokens}in/{result.output_tokens}out "
        f"(cached={result.cached_input_tokens}) | "
        f"cost=${result.est_cost_usd:.6f} | latency={result.latency_ms_total}ms]{reason}"
    )
    return 1 if result.error else 0


if __name__ == "__main__":
    raise SystemExit(main())
