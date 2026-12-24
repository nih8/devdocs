"""Milestone 1 tests: chunking safety, metadata completeness, citations, abstention."""

from __future__ import annotations

from pathlib import Path

from src import config
from src.answer import ABSTAIN_MESSAGE, answer_question, build_prompt, validate_citations
from src.gateway import LLMResponse
from src.ingest import chunk_doc, load_docs, resolve_includes, sha256_text
from src.schemas import Chunk, Doc, Retrieved


def _make_sample_doc(text: str, version: str = "0.168.4", path: str = "tutorial/query.md") -> Doc:
    return Doc(
        version=version,
        source_path=path,
        url="https://fastapi.tiangolo.com/tutorial/query/",
        text=text,
        content_hash=sha256_text(text),
    )


def _has_balanced_fences(text: str) -> bool:
    """Return True if every opening code fence in ``text`` has a matching close."""
    in_fence = False
    fence_char = ""
    fence_len = 0
    for line in text.splitlines():
        stripped = line.lstrip()
        if stripped.startswith("```") or stripped.startswith("~~~"):
            ch = stripped[0]
            n = len(stripped) - len(stripped.lstrip(ch))
            if not in_fence:
                in_fence = True
                fence_char = ch
                fence_len = n
            elif ch == fence_char and n >= fence_len and stripped[n:].strip() == "":
                in_fence = False
    return not in_fence


def test_chunker_never_splits_code_block() -> None:
    """Large fenced code blocks and headings inside code must stay intact."""
    code_lines = "\n".join(f"# comment line {i}\nvalue_{i} = {i}" for i in range(180))
    md = (
        "# Query Parameters\n\n"
        "Intro paragraph explaining query params.\n\n"
        "## Optional parameters\n\n"
        "Below is a long example:\n\n"
        f"```python\n{code_lines}\n```\n\n"
        "## Required parameters\n\n"
        "Another paragraph after the code block.\n"
    )
    doc = _make_sample_doc(md)
    chunks = chunk_doc(doc, max_tokens=200)

    assert len(chunks) >= 2
    code_chunks = [c for c in chunks if c.has_code]
    assert len(code_chunks) >= 1
    for c in chunks:
        assert _has_balanced_fences(c.text), f"Unbalanced fence in chunk {c.chunk_id}"
    # The entire code block should appear verbatim in a single chunk.
    assert any("value_0 = 0" in c.text and "value_179 = 179" in c.text for c in chunks)


def test_every_chunk_has_all_metadata() -> None:
    """Every emitted chunk must contain complete, non-empty required metadata."""
    md = (
        "# Main Title\n\n"
        "Some overview text.\n\n"
        "## Sub Section\n\n"
        "Details here with a snippet:\n\n"
        "```python\nfrom fastapi import FastAPI\napp = FastAPI()\n```\n"
    )
    doc = _make_sample_doc(md, version="0.99.1", path="tutorial/first-steps.md")
    chunks = chunk_doc(doc)

    assert chunks
    seen_ids: set[str] = set()
    for c in chunks:
        assert isinstance(c, Chunk)
        assert c.chunk_id.startswith("0.99.1:tutorial/first-steps.md#")
        assert c.chunk_id not in seen_ids
        seen_ids.add(c.chunk_id)
        assert c.text.startswith(c.heading_path)
        assert c.version == "0.99.1"
        assert c.source_path == "tutorial/first-steps.md"
        assert c.url.startswith("https://fastapi.tiangolo.com/")
        assert c.heading_path
        assert len(c.content_hash) == 64
        assert isinstance(c.has_code, bool)
        assert c.token_count > 0


def test_resolve_includes_both_styles(tmp_path: Path) -> None:
    """Both old {!..!} and new {* .. *} FastAPI include markers inline source code."""
    docs_dir = tmp_path / "docs" / "en" / "docs" / "tutorial"
    src_dir = tmp_path / "docs_src" / "query_params"
    docs_dir.mkdir(parents=True)
    src_dir.mkdir(parents=True)

    (src_dir / "ex1.py").write_text("x = 1\n", encoding="utf-8")
    (src_dir / "ex2.py").write_text("y = 2\n", encoding="utf-8")
    md_file = docs_dir / "page.md"
    md_file.write_text(
        "# Demo\n\n{!> ../../../docs_src/query_params/ex1.py!}\n\n"
        "{* ../../docs_src/query_params/ex2.py hl[1] *}\n",
        encoding="utf-8",
    )

    docs = load_docs(tmp_path, version="test")
    assert len(docs) == 1
    assert "```python\nx = 1\n```" in docs[0].text
    assert "```python\ny = 2\n```" in docs[0].text

    unresolved: list[tuple[str, str]] = []
    text = resolve_includes("{!../../../docs_src/missing.py!}", md_file, tmp_path, unresolved)
    assert len(unresolved) == 1
    assert "missing.py" in text


def test_citations_must_exist_in_prompt(tmp_path: Path, monkeypatch) -> None:
    """Invalid citation numbers are dropped and flagged; prompt numbers stay 1-based."""
    monkeypatch.setattr(config, "QUERY_LOG_PATH", tmp_path / "queries.jsonl")
    valid, invalid = validate_citations([1, 3, 2, 2, 0, 5, -1], num_sources=3)
    assert valid == [1, 2, 3]
    assert invalid == [0, 5, -1]

    chunks = [
        Chunk(
            chunk_id=f"0.168.4:a.md#s:{i}",
            text=f"Heading {i}\n\nContent {i}",
            version="0.168.4",
            source_path="a.md",
            url="https://fastapi.tiangolo.com/a/",
            heading_path=f"Heading {i}",
            content_hash="0" * 64,
            has_code=False,
            token_count=10,
        )
        for i in range(2)
    ]
    retrieved = [Retrieved(chunk=c, score=0.8, source="vector") for c in chunks]
    messages = build_prompt("How does X work?", retrieved)
    assert messages[0]["role"] == "system"
    assert "[1]" in messages[1]["content"]
    assert "[2]" in messages[1]["content"]
    assert messages[1]["content"].endswith("Question: How does X work?")

    def fake_llm(**_kwargs) -> LLMResponse:
        return LLMResponse(
            content='{"answerable": true, "answer": "Use X [1].", "citations": [1, 99]}',
            model="fake",
            route="small",
            input_tokens=100,
            output_tokens=20,
            cached_input_tokens=0,
            est_cost_usd=0.0,
            latency_ms=10,
        )

    ans = answer_question(
        "How does X work?",
        version="0.168.4",
        retrieved_override=retrieved,
        llm_fn=fake_llm,
        abstain_threshold=0.35,
    )
    assert ans.answerable is True
    assert ans.citations == [1]
    assert ans.invalid_citations == [99]
    assert len(ans.cited_chunks) == 1
    assert ans.cited_chunks[0].chunk_id == chunks[0].chunk_id


def test_off_topic_question_abstains_without_llm(tmp_path: Path, monkeypatch) -> None:
    """When top retrieval score is below threshold, abstain before calling the LLM."""
    monkeypatch.setattr(config, "QUERY_LOG_PATH", tmp_path / "queries.jsonl")
    called = False

    def fail_if_called(**_kwargs) -> LLMResponse:
        nonlocal called
        called = True
        raise AssertionError("LLM should not be called when abstaining by score threshold")

    low_chunk = Chunk(
        chunk_id="0.168.4:a.md#s:0",
        text="FastAPI intro\n\nFastAPI is a web framework.",
        version="0.168.4",
        source_path="a.md",
        url="https://fastapi.tiangolo.com/a/",
        heading_path="FastAPI intro",
        content_hash="0" * 64,
        has_code=False,
        token_count=10,
    )
    low_retrieved = [Retrieved(chunk=low_chunk, score=0.12, source="vector")]

    ans = answer_question(
        "What is the capital of France?",
        version="0.168.4",
        retrieved_override=low_retrieved,
        llm_fn=fail_if_called,
        abstain_threshold=0.35,
    )
    assert called is False
    assert ans.answerable is False
    assert ans.abstained_before_llm is True
    assert ans.citations == []
    assert ans.answer == ABSTAIN_MESSAGE


def test_duplicate_headings_produce_unique_chunk_ids() -> None:
    """Repeated headings inside one document must never collide on chunk_id."""
    md = (
        "# Title\n\nIntro.\n\n"
        "## Details\n\nFirst details.\n\n"
        "## Details\n\nSecond details.\n\n"
        "# Title\n\nRepeated H1.\n"
    )
    chunks = chunk_doc(_make_sample_doc(md, path="dup.md"))
    ids = [c.chunk_id for c in chunks]
    assert len(ids) == len(set(ids)), f"Duplicate chunk IDs found: {ids}"

