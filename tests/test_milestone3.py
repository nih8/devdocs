"""Unit tests for Milestone 3 retrieval upgrades."""

from __future__ import annotations

from unittest.mock import patch

from src.retrieve import detect_version_in_query, hybrid_search, resolve_version, retrieve
from src.schemas import Chunk, Retrieved


def _make_chunk(cid: str, text: str, version: str) -> Chunk:
    return Chunk(
        chunk_id=cid,
        text=text,
        version=version,
        source_path="docs/tutorial/query-params.md",
        url="",
        heading_path="Tutorial > Query Parameters",
        content_hash="abc123",
        has_code=False,
        token_count=20,
    )


def test_detect_version_in_query() -> None:
    avail = ["0.99.1", "latest"]
    assert detect_version_in_query("How did Pydantic work in FastAPI 0.99.1?", avail) == "0.99.1"
    assert detect_version_in_query("How do I use query params?", avail) is None


def test_resolve_version_defaults_to_latest() -> None:
    ver, defaulted = resolve_version("How do I use Depends?", None, ["0.99.1", "latest"])
    assert ver == "latest"
    assert defaulted is True

    ver, defaulted = resolve_version("How do I use Depends?", "0.99.1", ["0.99.1", "latest"])
    assert ver == "0.99.1"
    assert defaulted is False


def test_hybrid_search_finds_exact_term_and_respects_version() -> None:
    c_old = _make_chunk("0.99.1:a#1:0", "Old docs about Query", "0.99.1")
    c_new = _make_chunk("latest:b#1:0", "Error: RequestValidationError raised here", "latest")

    vec_hits = [Retrieved(chunk=c_old, score=0.9, source="vector")]
    bm25_hits = [Retrieved(chunk=c_new, score=5.2, source="bm25")]

    with patch("src.retrieve.vector_search", return_value=vec_hits), patch(
        "src.retrieve.bm25_search", return_value=bm25_hits
    ):
        results = hybrid_search("RequestValidationError", k=2, version="latest")
        ids = [r.chunk.chunk_id for r in results]
        assert "latest:b#1:0" in ids
        assert all(r.source == "fused" for r in results)


def test_retrieve_invalid_mode_raises() -> None:
    try:
        retrieve("test", mode="unknown_mode")
        assert False, "Expected ValueError for invalid retrieval mode"
    except ValueError:
        pass