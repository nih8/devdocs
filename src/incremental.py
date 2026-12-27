"""Incremental re-indexing by SHA-256 content_hash."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable


@dataclass
class IncrementalDiff:
    added: list[str] = field(default_factory=list)
    changed: list[str] = field(default_factory=list)
    removed: list[str] = field(default_factory=list)
    unchanged: list[str] = field(default_factory=list)

    def summary(self) -> str:
        return (
            f"changed={len(self.changed)} / "
            f"added={len(self.added)} / "
            f"removed={len(self.removed)} "
            f"(unchanged={len(self.unchanged)})"
        )


def compute_content_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def sync_directory(
    docs_dir: Path,
    manifest_path: Path,
    chunks_store: dict[str, list[dict]],
    chunk_fn: Callable[[str, str, str], list[dict]],
    pattern: str = "*.md",
) -> IncrementalDiff:
    """Incrementally sync ``docs_dir`` into ``chunks_store`` using ``content_hash``.

    Args:
        docs_dir: Folder containing source markdown/doc files.
        manifest_path: JSON file storing ``{rel_path: content_hash}``.
        chunks_store: Mutable mapping ``{rel_path: [chunk_dicts]}``.
        chunk_fn: Function ``(rel_path, text, content_hash) -> list[dict]``.
        pattern: Glob pattern for source files.
    """
    old_manifest: dict[str, str] = {}
    if manifest_path.exists():
        old_manifest = json.loads(manifest_path.read_text(encoding="utf-8"))

    new_manifest: dict[str, str] = {}
    diff = IncrementalDiff()

    current_files = {
        str(p.relative_to(docs_dir).as_posix()): p
        for p in sorted(docs_dir.rglob(pattern))
        if p.is_file()
    }

    for rel_path, fpath in current_files.items():
        text = fpath.read_text(encoding="utf-8")
        chash = compute_content_hash(text)
        new_manifest[rel_path] = chash

        if rel_path not in old_manifest:
            diff.added.append(rel_path)
            chunks_store[rel_path] = chunk_fn(rel_path, text, chash)
        elif old_manifest[rel_path] != chash:
            diff.changed.append(rel_path)
            chunks_store[rel_path] = chunk_fn(rel_path, text, chash)
        else:
            diff.unchanged.append(rel_path)

    for rel_path in list(old_manifest.keys()):
        if rel_path not in new_manifest:
            diff.removed.append(rel_path)
            chunks_store.pop(rel_path, None)

    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    manifest_path.write_text(
        json.dumps(new_manifest, indent=2, sort_keys=True),
        encoding="utf-8",
    )
    print(f"[incremental ingest] {diff.summary()}")
    return diff