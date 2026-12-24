"""List Markdown documentation files per version in data/raw/ and print counts.

Usage:
    python scripts/list_docs.py
    python scripts/list_docs.py --verbose
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from src.config import RAW_DOCS_DIR  # noqa: E402


def find_markdown_files(version_dir: Path) -> list[Path]:
    """Return sorted Markdown files inside ``docs/en/docs`` (or all if absent)."""
    en_docs = version_dir / "docs" / "en" / "docs"
    search_root = en_docs if en_docs.exists() else version_dir
    return sorted(p for p in search_root.rglob("*.md") if p.is_file())


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="List Markdown documentation files per cloned version."
    )
    parser.add_argument(
        "--verbose",
        action="store_true",
        help="Print every Markdown file path under each version.",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    if not RAW_DOCS_DIR.exists():
        print(f"No docs directory found at {RAW_DOCS_DIR}.")
        return 0

    versions = sorted(p for p in RAW_DOCS_DIR.iterdir() if p.is_dir())
    if not versions:
        print(f"No versions cloned yet in {RAW_DOCS_DIR}.")
        print("Run: python scripts/fetch_docs.py --versions <old_tag> <new_tag>")
        return 0

    total = 0
    for version_dir in versions:
        md_files = find_markdown_files(version_dir)
        docs_src = version_dir / "docs_src"
        py_examples = (
            sum(1 for p in docs_src.rglob("*.py") if p.is_file())
            if docs_src.exists()
            else 0
        )
        print(
            f"Version {version_dir.name}: {len(md_files)} markdown files, "
            f"{py_examples} docs_src .py files"
        )
        if args.verbose:
            for md_path in md_files:
                print(f"  {md_path.relative_to(version_dir).as_posix()}")
        total += len(md_files)

    print(f"Total: {len(versions)} version(s), {total} markdown files")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
