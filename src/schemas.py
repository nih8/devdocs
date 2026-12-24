"""Data contracts shared across ingestion, retrieval, answering, logging, and evals."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, model_validator

RetrievalSource = Literal["vector", "bm25", "fused", "reranked"]
RetrievalMode = Literal["vector", "hybrid", "hybrid_rerank"]
QuestionType = Literal[
    "single", "multi", "exact_term", "version_sensitive", "unanswerable"
]
RouteType = Literal["small", "escalated", "fallback", "cache"]


class Doc(BaseModel):
    """A single raw Markdown documentation file loaded for a specific version."""

    version: str
    source_path: str
    url: str = ""
    text: str
    content_hash: str


class Chunk(BaseModel):
    """A heading-aware chunk derived from a documentation file."""

    chunk_id: str  # f"{version}:{relative_path}#{heading_slug}:{index}"
    text: str  # heading path prepended to body
    version: str
    source_path: str
    url: str = ""
    heading_path: str
    content_hash: str
    has_code: bool
    token_count: int = Field(ge=0)


class Retrieved(BaseModel):
    """A retrieved chunk with its final ranking score and provenance."""

    chunk: Chunk
    score: float
    source: RetrievalSource


class ModelAnswer(BaseModel):
    """Structured JSON answer returned by the LLM."""

    answerable: bool
    answer: str
    citations: list[int] = Field(default_factory=list)

    @model_validator(mode="after")
    def _enforce_unanswerable_citations(self) -> "ModelAnswer":
        if not self.answerable and self.citations:
            self.citations = []
        return self


class FinalAnswer(BaseModel):
    """End-to-end result returned by ``answer_question``."""

    query_id: str
    question: str
    version: str
    retrieval_mode: RetrievalMode
    answerable: bool
    answer: str
    citations: list[int] = Field(default_factory=list)
    cited_chunks: list[Chunk] = Field(default_factory=list)
    retrieved: list[Retrieved] = Field(default_factory=list)
    invalid_citations: list[int] = Field(default_factory=list)
    abstained_before_llm: bool = False
    model: str = ""
    route: RouteType = "small"
    input_tokens: int = 0
    output_tokens: int = 0
    cached_input_tokens: int = 0
    est_cost_usd: float = 0.0
    latency_ms_total: int = 0
    retries: int = 0
    prompt_version: str = ""
    error: str | None = None


class GoldenRecord(BaseModel):
    """Evaluation record in ``data/golden_set.json``."""

    id: str
    question: str
    version: str
    type: QuestionType
    expected_chunk_ids: list[str] = Field(default_factory=list)
    reference_answer: str | None = None
    answerable: bool
    held_out: bool = False


class JudgeVerdict(BaseModel):
    """Structured output returned by the groundedness judge."""

    grounded: bool
    unsupported_claims: list[str] = Field(default_factory=list)


class QueryLogRecord(BaseModel):
    """One JSON line written per query by ``gateway.py``."""

    ts: str
    query_id: str
    question_redacted: str
    version_filter: str
    retrieval_mode: RetrievalMode
    top_chunk_ids: list[str] = Field(default_factory=list)
    model: str
    route: RouteType
    input_tokens: int = 0
    output_tokens: int = 0
    cached_input_tokens: int = 0
    est_cost_usd: float = 0.0
    latency_ms_total: int = 0
    retries: int = 0
    answerable: bool
    prompt_version: str
    error: str | None = None
