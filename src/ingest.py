"""Documentation ingestion: load Markdown, resolve includes, chunk safely, and index.

Milestone 1 implements full rebuild indexing into Chroma.
Incremental re-indexing by content_hash is added in Milestone 5.

CLI:
    python -m src.ingest --version 0.168.4 --rebuild
"""

from __future__ import annotations

import argparse
import hashlib
import logging
import math
import re
import sys
from pathlib import Path
from typing import Any

import chromadb

from src import config
from src.schemas import Chunk, Doc
import pickle
import re
from rank_bm25 import BM25Okapi
from src import config

_TOKEN_RE = re.compile(r"[A-Za-z0-9_./:-]+")

logger = logging.getLogger(__name__)

# Matches FastAPI include directives:
#   old style: {!> ../../../docs_src/query_params/tutorial002.py!} or {!../../docs_src/...!}
#   new style: {* ../../docs_src/query_params/tutorial002.py hl[3:5] *}
_INCLUDE_RE = re.compile(r"\{([!*])>?\s*([^\s!*]+)(?:\s+[^!*]*)?\s*\1\}")
_HEADING_RE = re.compile(r"^(#{1,6})\s+(.+?)\s*$")
_FENCE_RE = re.compile(r"^(\s*)(`{3,}|~{3,})(.*)$")
_HTML_COMMENT_RE = re.compile(r"<!--.*?-->", re.DOTALL)
_SLUG_RE = re.compile(r"[^a-z0-9]+")

_EXT_TO_LANG: dict[str, str] = {
    ".py": "python",
    ".sh": "bash",
    ".bash": "bash",
    ".yaml": "yaml",
    ".yml": "yaml",
    ".toml": "toml",
    ".json": "json",
    ".ini": "ini",
    ".txt": "text",
    ".md": "markdown",
    ".html": "html",
    ".js": "javascript",
    ".ts": "typescript",
    ".dockerfile": "dockerfile",
}


def sha256_text(text: str) -> str:
    """Return the hex SHA-256 hash of a UTF-8 string."""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def estimate_tokens(text: str) -> int:
    """Deterministically estimate token count without loading an external tokenizer."""
    words = text.split()
    if not words:
        return 0
    return max(1, int(math.ceil(len(words) * 1.3)))


def slugify(text: str) -> str:
    """Convert a heading string into a stable URL/ID slug."""
    slug = _SLUG_RE.sub("-", text.lower()).strip("-")
    return slug or "section"


def derive_docs_url(rel_path: str) -> str:
    """Derive a public FastAPI docs URL from a path relative to ``docs/en/docs``."""
    posix = rel_path.replace("\\", "/")
    if not posix.endswith(".md"):
        return ""
    stem = posix[:-3]
    if stem == "index":
        return f"{config.FASTAPI_DOCS_BASE_URL}/"
    if stem.endswith("/index"):
        stem = stem[:-6]
    return f"{config.FASTAPI_DOCS_BASE_URL}/{stem}/"


def resolve_includes(
    text: str,
    md_path: Path,
    version_dir: Path,
    unresolved: list[tuple[str, str]] | None = None,
) -> str:
    """Inline FastAPI ``{!...!}`` and ``{* ... *}`` code include markers as fenced blocks."""
    en_docs_dir = version_dir / "docs" / "en" / "docs"

    def _replace(match: re.Match[str]) -> str:
        raw_target = match.group(2).strip()
        # Try relative to markdown file, docs/en/ (mkdocs root), docs/en/docs, and repo root.
        candidates = [
            (md_path.parent / raw_target).resolve(),
            (version_dir / "docs" / "en" / raw_target).resolve(),
            (en_docs_dir / raw_target).resolve(),
            (version_dir / raw_target).resolve(),
        ]
        target_file: Path | None = None
        for cand in candidates:
            if cand.is_file():
                target_file = cand
                break

        if target_file is None:
            if unresolved is not None:
                unresolved.append((str(md_path), raw_target))
            return match.group(0)

        try:
            code = target_file.read_text(encoding="utf-8", errors="replace").rstrip()
        except OSError:
            if unresolved is not None:
                unresolved.append((str(md_path), raw_target))
            return match.group(0)

        lang = _EXT_TO_LANG.get(target_file.suffix.lower(), "")
        fence = "````" if "```" in code else "```"
        return f"\n{fence}{lang}\n{code}\n{fence}\n"

    return _INCLUDE_RE.sub(_replace, text)


def clean_markdown(text: str) -> str:
    """Normalize Markdown text while preserving fenced code blocks intact."""
    text = text.replace("\r\n", "\n").replace("\r", "\n")

    lines = text.split("\n")
    out_lines: list[str] = []
    in_fence = False
    fence_char = ""
    fence_len = 0

    for line in lines:
        fence_match = _FENCE_RE.match(line)
        if fence_match:
            marker = fence_match.group(2)
            if not in_fence:
                in_fence = True
                fence_char = marker[0]
                fence_len = len(marker)
            elif marker[0] == fence_char and len(marker) >= fence_len:
                in_fence = False
                fence_char = ""
                fence_len = 0
            out_lines.append(line)
            continue

        if in_fence:
            out_lines.append(line)
        else:
            # Strip trailing spaces outside code blocks.
            out_lines.append(line.rstrip())

    cleaned = "\n".join(out_lines)
    # Remove HTML comments only outside fenced code blocks by splitting on code fences.
    cleaned = _strip_html_comments_outside_code(cleaned)
    # Collapse 3+ consecutive blank lines to 2.
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned)
    return cleaned.strip()


def _strip_html_comments_outside_code(text: str) -> str:
    """Remove HTML comments without touching anything inside fenced code blocks."""
    blocks = _split_into_atomic_blocks(text)
    result: list[str] = []
    for block, is_code in blocks:
        if is_code:
            result.append(block)
        else:
            result.append(_HTML_COMMENT_RE.sub("", block))
    return "\n\n".join(b for b in result if b.strip())


def _split_into_atomic_blocks(text: str) -> list[tuple[str, bool]]:
    """Split Markdown into ``(block_text, is_fenced_code)`` tuples.

    Fenced code blocks are never split across items, and nested fences using
    longer markers (e.g. 4 backticks around 3 backticks) are handled properly.
    """
    lines = text.split("\n")
    blocks: list[tuple[str, bool]] = []
    buf: list[str] = []
    in_fence = False
    fence_char = ""
    fence_len = 0

    def _flush_prose() -> None:
        chunk = "\n".join(buf).strip()
        if chunk:
            blocks.append((chunk, False))
        buf.clear()

    for line in lines:
        fence_match = _FENCE_RE.match(line)
        if fence_match:
            marker = fence_match.group(2)
            if not in_fence:
                _flush_prose()
                in_fence = True
                fence_char = marker[0]
                fence_len = len(marker)
                buf.append(line)
                continue
            if marker[0] == fence_char and len(marker) >= fence_len and not fence_match.group(3).strip():
                buf.append(line)
                blocks.append(("\n".join(buf), True))
                buf.clear()
                in_fence = False
                fence_char = ""
                fence_len = 0
                continue

        if in_fence:
            buf.append(line)
        elif line.strip() == "":
            _flush_prose()
        else:
            buf.append(line)

    if buf:
        content = "\n".join(buf)
        if in_fence:
            blocks.append((content, True))
        elif content.strip():
            blocks.append((content.strip(), False))

    return blocks


def load_docs(version_dir: Path, version: str | None = None) -> list[Doc]:
    """Load all English Markdown docs under ``version_dir``, resolving code includes."""
    ver = version or version_dir.name
    en_docs_dir = version_dir / "docs" / "en" / "docs"
    has_fastapi_layout = en_docs_dir.is_dir()
    search_root = en_docs_dir if has_fastapi_layout else version_dir

    if not search_root.is_dir():
        raise FileNotFoundError(f"Docs directory not found: {search_root}")

    unresolved: list[tuple[str, str]] = []
    docs: list[Doc] = []

    for md_path in sorted(search_root.rglob("*.md")):
        if not md_path.is_file():
            continue
        raw_text = md_path.read_text(encoding="utf-8", errors="replace")
        content_hash = sha256_text(raw_text)
        expanded = resolve_includes(raw_text, md_path, version_dir, unresolved=unresolved)
        cleaned = clean_markdown(expanded)
        if not cleaned:
            continue
        rel_path = md_path.relative_to(search_root).as_posix()
        url = derive_docs_url(rel_path) if has_fastapi_layout else ""
        docs.append(
            Doc(
                version=ver,
                source_path=rel_path,
                url=url,
                text=cleaned,
                content_hash=content_hash,
            )
        )

    if unresolved:
        sample = unresolved[:10]
        logger.warning(
            "Version %s: %d unresolved include marker(s). Sample: %s",
            ver,
            len(unresolved),
            sample,
        )
        print(
            f"[warn] Version {ver}: {len(unresolved)} unresolved include marker(s). "
            f"First few: {[t for _, t in sample[:5]]}"
        )

    return docs


def _split_blocks_into_sections(
    text: str, default_heading: str
) -> list[tuple[str, list[tuple[str, bool]]]]:
    """Group atomic blocks into sections split on ``##`` and ``###`` headings."""
    blocks = _split_into_atomic_blocks(text)
    sections: list[tuple[str, list[tuple[str, bool]]]] = []

    h1 = default_heading
    h2 = ""
    h3 = ""
    current_blocks: list[tuple[str, bool]] = []

    def _current_path() -> str:
        parts = [p for p in (h1, h2, h3) if p]
        return " > ".join(parts) or default_heading

    current_path = _current_path()

    def _flush() -> None:
        if current_blocks:
            sections.append((current_path, list(current_blocks)))
            current_blocks.clear()

    for block, is_code in blocks:
        if is_code:
            current_blocks.append((block, True))
            continue

        # A prose block may contain a heading line followed immediately by paragraph text.
        sub_lines: list[str] = []
        for line in block.split("\n"):
            m = _HEADING_RE.match(line)
            if m and len(m.group(1)) in (1, 2, 3):
                level = len(m.group(1))
                title = m.group(2).strip()
                # Strip inline markdown links from heading display text lightly.
                title = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", title)
                if sub_lines:
                    prose = "\n".join(sub_lines).strip()
                    if prose:
                        current_blocks.append((prose, False))
                    sub_lines.clear()

                if level == 1:
                    _flush()
                    h1, h2, h3 = title, "", ""
                elif level == 2:
                    _flush()
                    h2, h3 = title, ""
                elif level == 3:
                    _flush()
                    h3 = title
                current_path = _current_path()
            else:
                sub_lines.append(line)

        if sub_lines:
            prose = "\n".join(sub_lines).strip()
            if prose:
                current_blocks.append((prose, False))

    _flush()
    return sections


def _has_fenced_code(text: str) -> bool:
    """Return True if ``text`` contains at least one fenced code block marker."""
    return bool(re.search(r"^\s*(?:`{3,}|~{3,})", text, re.MULTILINE))


def chunk_doc(
    doc: Doc,
    *,
    min_tokens: int = config.CHUNK_TARGET_MIN_TOKENS,
    max_tokens: int = config.CHUNK_TARGET_MAX_TOKENS,
    overlap_ratio: float = config.CHUNK_OVERLAP_RATIO,
) -> list[Chunk]:
    """Split a ``Doc`` into heading-aware chunks without breaking fenced code blocks.

    Target chunk size is ``min_tokens``–``max_tokens`` tokens. Longer sections are
    split on atomic block/paragraph boundaries with overlap equal to roughly
    ``overlap_ratio * max_tokens`` tokens. A single fenced code block larger than
    ``max_tokens`` is always kept intact in its own chunk.
    """
    _ = min_tokens  # retained for parameter sweep interface
    default_heading = Path(doc.source_path).stem.replace("-", " ").replace("_", " ").title()
    sections = _split_blocks_into_sections(doc.text, default_heading=default_heading)
    overlap_budget = max(1, int(max_tokens * overlap_ratio))

    chunks: list[Chunk] = []
    slug_counters: dict[str, int] = {}
    for heading_path, blocks in sections:
        heading_slug = slugify(heading_path)
        prefix = f"{heading_path}\n\n"
        prefix_tokens = estimate_tokens(prefix)

        packed: list[list[tuple[str, bool]]] = []
        current: list[tuple[str, bool]] = []
        current_tokens = prefix_tokens

        for block, is_code in blocks:
            block_tokens = estimate_tokens(block)
            if current and (current_tokens + block_tokens > max_tokens):
                packed.append(current)
                # Carry trailing blocks up to overlap_budget (skip huge single blocks).
                overlap: list[tuple[str, bool]] = []
                overlap_tok = 0
                for prev_block, prev_is_code in reversed(current):
                    pt = estimate_tokens(prev_block)
                    if overlap and overlap_tok + pt > overlap_budget:
                        break
                    if pt > max_tokens:
                        break
                    overlap.insert(0, (prev_block, prev_is_code))
                    overlap_tok += pt
                    if overlap_tok >= overlap_budget:
                        break
                current = overlap
                current_tokens = prefix_tokens + overlap_tok

            current.append((block, is_code))
            current_tokens += block_tokens

        if current:
            packed.append(current)

        for group in packed:
            idx = slug_counters.get(heading_slug, 0)
            slug_counters[heading_slug] = idx + 1
            body = "\n\n".join(b for b, _ in group)
            full_text = f"{prefix}{body}"
            has_code = any(is_code for _, is_code in group) or _has_fenced_code(body)
            chunk_id = f"{doc.version}:{doc.source_path}#{heading_slug}:{idx}"
            chunks.append(
                Chunk(
                    chunk_id=chunk_id,
                    text=full_text,
                    version=doc.version,
                    source_path=doc.source_path,
                    url=doc.url,
                    heading_path=heading_path,
                    content_hash=doc.content_hash,
                    has_code=has_code,
                    token_count=estimate_tokens(full_text),
                )
            )

    return chunks


def _chunk_metadata(chunk: Chunk) -> dict[str, Any]:
    return {
        "chunk_id": chunk.chunk_id,
        "version": chunk.version,
        "source_path": chunk.source_path,
        "url": chunk.url,
        "heading_path": chunk.heading_path,
        "content_hash": chunk.content_hash,
        "has_code": chunk.has_code,
        "token_count": chunk.token_count,
    }


def build_index(
    chunks: list[Chunk],
    version: str,
    *,
    rebuild: bool = False,
    chroma_dir: Path | None = None,
    collection_name: str | None = None,
    batch_size: int = 128,
) -> int:
    """Embed ``chunks`` and upsert them into Chroma for ``version``.

    Returns the number of indexed chunks.
    """
    from sentence_transformers import SentenceTransformer

    target_dir = chroma_dir or config.CHROMA_DIR
    target_dir.mkdir(parents=True, exist_ok=True)
    client = chromadb.PersistentClient(path=str(target_dir))
    collection = client.get_or_create_collection(
        name=collection_name or config.CHROMA_COLLECTION,
        metadata={"hnsw:space": "cosine"},
    )

    if rebuild:
        existing = collection.get(where={"version": version}, include=[])
        if existing.get("ids"):
            collection.delete(where={"version": version})
            print(f"[rebuild] Deleted {len(existing['ids'])} existing chunks for {version}")

    if not chunks:
        return 0

    embedder = SentenceTransformer(config.EMBEDDING_MODEL)
    total = len(chunks)
    for start in range(0, total, batch_size):
        batch = chunks[start : start + batch_size]
        texts = [c.text for c in batch]
        embeddings = embedder.encode(
            texts,
            batch_size=min(64, len(texts)),
            normalize_embeddings=True,
            show_progress_bar=False,
        ).tolist()
        collection.upsert(
            ids=[c.chunk_id for c in batch],
            documents=texts,
            metadatas=[_chunk_metadata(c) for c in batch],
            embeddings=embeddings,
        )
        done = min(start + batch_size, total)
        print(f"[index] {version}: {done}/{total} chunks indexed", flush=True)

    return total


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Ingest FastAPI Markdown docs for a single version into Chroma."
    )
    parser.add_argument(
        "--version",
        required=True,
        help="Version folder name inside data/raw/ (e.g. 0.99.1 or 0.168.4).",
    )
    parser.add_argument(
        "--rebuild",
        action="store_true",
        help="Delete existing chunks for this version before indexing.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Load and chunk docs and print counts without embedding or writing to Chroma.",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    version = config.resolve_version(args.version)
    version_dir = config.RAW_DOCS_DIR / version
    if not version_dir.is_dir():
        print(f"Error: version folder not found: {version_dir}", file=sys.stderr)
        print(f"Run: python scripts/fetch_docs.py --versions {version}", file=sys.stderr)
        return 1

    print(f"[load] Loading docs for version {version} from {version_dir} ...")
    docs = load_docs(version_dir, version=version)
    chunks: list[Chunk] = []
    for doc in docs:
        chunks.extend(chunk_doc(doc))

    code_chunks = sum(1 for c in chunks if c.has_code)
    print(
        f"[chunk] Version {version}: {len(docs)} docs -> {len(chunks)} chunks "
        f"({code_chunks} with code)"
    )

    if args.dry_run:
        return 0
    save_bm25_index(chunks, version=version, rebuild=args.rebuild)
    count = build_index(chunks, version=version, rebuild=args.rebuild)
    print(f"[done] Indexed {count} chunks for version {version}.")
    return 0

def save_bm25_index(chunks: list[Chunk], version: str, rebuild: bool = False) -> None:
    """Build and persist BM25 index alongside the Chroma collection, preserving other versions."""
    config.BM25_PATH.parent.mkdir(parents=True, exist_ok=True)

    existing_chunks: list[Chunk] = []
    if config.BM25_PATH.exists():
        with config.BM25_PATH.open("rb") as f:
            data = pickle.load(f)
            existing_chunks = data.get("chunks", [])

    # Keep chunks from other versions; replace this version's chunks
    merged = [c for c in existing_chunks if c.version != version]
    merged.extend(chunks)

    tokenized_corpus = [[t.lower() for t in _TOKEN_RE.findall(c.text)] for c in merged]
    bm25 = BM25Okapi(tokenized_corpus)
    with config.BM25_PATH.open("wb") as f:
        pickle.dump({"bm25": bm25, "chunks": merged}, f)
    print(f"Saved BM25 index ({len(merged)} total chunks, updated version {version}) -> {config.BM25_PATH}")

if __name__ == "__main__":
    raise SystemExit(main())
