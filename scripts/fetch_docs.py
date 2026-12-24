"""Clone FastAPI documentation at specified git tags into data/raw/<version>/.

Usage:
    python scripts/fetch_docs.py --list-tags
    python scripts/fetch_docs.py --versions 0.99.1 0.168.4
    python scripts/fetch_docs.py --versions 0.99.1 0.168.4 --force
"""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from src.config import FASTAPI_REPO_URL, RAW_DOCS_DIR  # noqa: E402


def list_remote_tags(repo_url: str) -> list[str]:
    """Return sorted version tags from the remote repository."""
    result = subprocess.run(
        ["git", "ls-remote", "--tags", "--refs", repo_url],
        capture_output=True,
        text=True,
        check=True,
    )
    tags: list[str] = []
    for line in result.stdout.splitlines():
        parts = line.split("\t", 1)
        if len(parts) == 2 and parts[1].startswith("refs/tags/"):
            tags.append(parts[1].removeprefix("refs/tags/"))
    return sorted(tags)


def clone_tag(repo_url: str, tag: str, dest_dir: Path, force: bool = False) -> None:
    """Shallow sparse-clone English docs and docs_src for a single git tag."""
    if dest_dir.exists():
        if not force:
            print(f"[skip] {tag}: {dest_dir} already exists (use --force to re-clone)")
            return
        shutil.rmtree(dest_dir)

    dest_dir.parent.mkdir(parents=True, exist_ok=True)
    print(f"[clone] Fetching {tag} into {dest_dir} ...")

    subprocess.run(
        [
            "git",
            "clone",
            "--depth",
            "1",
            "--branch",
            tag,
            "--filter=blob:none",
            "--sparse",
            repo_url,
            str(dest_dir),
        ],
        check=True,
    )
    subprocess.run(
        ["git", "-C", str(dest_dir), "sparse-checkout", "set", "docs/en/docs", "docs_src"],
        check=True,
    )
    print(f"[done] {tag} ready at {dest_dir}")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Clone FastAPI docs at two git tags into data/raw/<version>/."
    )
    parser.add_argument(
        "--list-tags",
        action="store_true",
        help="List available tags from the FastAPI repository and exit.",
    )
    parser.add_argument(
        "--versions",
        nargs="+",
        metavar="TAG",
        help="One or more git tags to clone (e.g. 0.99.1 0.168.4).",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Delete and re-clone existing version folders.",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    if args.list_tags:
        tags = list_remote_tags(FASTAPI_REPO_URL)
        print(f"Found {len(tags)} tags in {FASTAPI_REPO_URL}:")
        for tag in tags:
            print(f"  {tag}")
        return 0

    if not args.versions:
        print("Error: provide --versions <tag1> <tag2> or --list-tags.", file=sys.stderr)
        return 2

    for tag in args.versions:
        dest = RAW_DOCS_DIR / tag
        clone_tag(FASTAPI_REPO_URL, tag, dest, force=args.force)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
