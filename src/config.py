"""Central configuration for paths, models, retrieval parameters, and pricing.

All secrets are read strictly from environment variables (loaded from `.env` if
present). Nothing sensitive is hardcoded here.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv


PROJECT_ROOT = Path(__file__).resolve().parent.parent
load_dotenv(PROJECT_ROOT / ".env")

# Reproducibility
RANDOM_SEED: int = 42

# Paths
DATA_DIR: Path = PROJECT_ROOT / "data"
RAW_DOCS_DIR: Path = DATA_DIR / "raw"
POISONED_DOCS_DIR: Path = DATA_DIR / "poisoned"
GOLDEN_SET_PATH: Path = DATA_DIR / "golden_set.json"
CHROMA_DIR: Path = DATA_DIR / "chroma"
POISONED_CHROMA_DIR: Path = DATA_DIR / "poisoned_chroma"
BM25_DIR: Path = DATA_DIR / "bm25"
CACHE_DIR: Path = DATA_DIR / "cache"
EVAL_CACHE_DIR: Path = CACHE_DIR / "evals"
RESPONSE_CACHE_DIR: Path = CACHE_DIR / "responses"
LOGS_DIR: Path = PROJECT_ROOT / "logs"
QUERY_LOG_PATH: Path = LOGS_DIR / "queries.jsonl"

# Documentation source
FASTAPI_REPO_URL: str = "https://github.com/fastapi/fastapi.git"
FASTAPI_DOCS_BASE_URL: str = "https://fastapi.tiangolo.com"
OLD_VERSION: str = "0.99.1"
LATEST_VERSION: str = "0.168.4"
DEFAULT_VERSION: str = os.getenv("DOCS_DEFAULT_VERSION", "latest")


def resolve_version(version: str | None) -> str:
    """Resolve ``None`` or ``"latest"`` to the concrete latest cloned tag."""
    if not version or version == "latest":
        return LATEST_VERSION
    return version

# Embedding & reranking models (local sentence-transformers)
EMBEDDING_MODEL: str = os.getenv("EMBEDDING_MODEL", "BAAI/bge-small-en-v1.5")
RERANKER_MODEL: str = os.getenv(
    "RERANKER_MODEL", "cross-encoder/ms-marco-MiniLM-L-6-v2"
)

# Chroma collection names
CHROMA_COLLECTION: str = "fastapi_docs"
POISONED_CHROMA_COLLECTION: str = "fastapi_docs_poisoned_test"

# Chunking targets (tokens)
CHUNK_TARGET_MIN_TOKENS: int = 300
CHUNK_TARGET_MAX_TOKENS: int = 500
CHUNK_OVERLAP_RATIO: float = 0.12

# Retrieval defaults
DEFAULT_RETRIEVAL_MODE: str = "vector"  # updated in Milestone 3
VECTOR_TOP_K: int = 30
BM25_TOP_K: int = 30
RERANK_CANDIDATES: int = 40
FINAL_TOP_K: int = 5
RRF_K: int = 60

# Abstention & confidence thresholds
# Score scale depends on retrieval mode; calibrated against golden set in Milestone 2/3.
ABSTAIN_THRESHOLD: float = 0.35
LOW_CONFIDENCE_THRESHOLD: float = 0.50
LONG_QUESTION_WORDS: int = 20

# LLM models (Groq OpenAI-compatible API; verified against console.groq.com)
LLM_PROVIDER: str = os.getenv("LLM_PROVIDER", "groq")
GROQ_BASE_URL: str = os.getenv("GROQ_BASE_URL", "https://api.groq.com/openai/v1")
SMALL_MODEL: str = os.getenv("SMALL_MODEL", "openai/gpt-oss-20b")
LARGE_MODEL: str = os.getenv("LARGE_MODEL", "openai/gpt-oss-120b")
JUDGE_MODEL: str = os.getenv("JUDGE_MODEL", "openai/gpt-oss-120b")
FALLBACK_MODEL: str = os.getenv("FALLBACK_MODEL", LARGE_MODEL)

# LLM prompt & budget settings
PROMPT_VERSION: str = "v1"
MAX_CONTEXT_TOKENS: int = 3500
MAX_OUTPUT_TOKENS: int = 1200
REQUEST_TIMEOUT_SECONDS: float = 30.0
MAX_RETRIES: int = 3
RETRY_BASE_DELAY_SECONDS: float = 0.5
RETRY_MAX_DELAY_SECONDS: float = 8.0
ENABLE_PROMPT_CACHING: bool = True
ENABLE_EXACT_CACHE: bool = os.getenv("ENABLE_EXACT_CACHE", "false").lower() == "true"

# Fault injection for reliability testing (e.g. "timeout", "rate_limit", "500")
GATEWAY_FAULT: str = os.getenv("GATEWAY_FAULT", "")

# Paths (adjust if already defined)
BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
INDEX_DIR = DATA_DIR / "index"
CHROMA_DIR = INDEX_DIR / "chroma"
BM25_PATH = INDEX_DIR / "bm25_index.pkl"

# Retrieval & Milestone 3 settings
DEFAULT_VERSION = "latest"
RRF_K = 60
RERANKER_MODEL = "cross-encoder/ms-marco-MiniLM-L-6-v2"
HYBRID_CANDIDATE_K = 40      # candidates pulled per retriever before RRF
RERANK_CANDIDATE_K = 40      # candidates sent to cross-encoder
TOP_K_DEFAULT = 5            # final chunks returned to LLM

# Version-aware abstention threshold (tune after running evals)
ABSTAIN_THRESHOLD_VECTOR = 0.35
ABSTAIN_THRESHOLD_HYBRID = 0.015
ABSTAIN_THRESHOLD_RERANK = -2.0  # cross-encoder logits can be negative


@dataclass(frozen=True)
class ModelPricing:
    """USD per 1,000,000 tokens (standard tier <= 100K prompt tokens)."""

    input_per_mtok: float
    output_per_mtok: float
    cache_write_per_mtok: float
    cache_read_per_mtok: float


# Source: Groq official pricing (verified 2026-12-24; automatic prompt caching gives 50% off cached input)
MODEL_PRICING: dict[str, ModelPricing] = {
    "openai/gpt-oss-20b": ModelPricing(
        input_per_mtok=0.075,
        output_per_mtok=0.30,
        cache_write_per_mtok=0.075,
        cache_read_per_mtok=0.0375,
    ),
    "openai/gpt-oss-120b": ModelPricing(
        input_per_mtok=0.15,
        output_per_mtok=0.60,
        cache_write_per_mtok=0.15,
        cache_read_per_mtok=0.075,
    ),
}


def get_groq_api_key() -> str:
    """Return the Groq API key from the environment, or empty string if unset."""
    return os.getenv("GROQ_API_KEY", "").strip()


def estimate_cost_usd(
    model: str,
    input_tokens: int,
    output_tokens: int,
    cache_read_tokens: int = 0,
    cache_write_tokens: int = 0,
) -> float:
    """Estimate USD cost for an LLM call using ``MODEL_PRICING``.

    Returns 0.0 if the model is not present in the pricing table.
    """
    pricing = MODEL_PRICING.get(model)
    if pricing is None:
        return 0.0
    cost = (
        input_tokens * pricing.input_per_mtok
        + output_tokens * pricing.output_per_mtok
        + cache_read_tokens * pricing.cache_read_per_mtok
        + cache_write_tokens * pricing.cache_write_per_mtok
    ) / 1_000_000.0
    return round(cost, 8)
