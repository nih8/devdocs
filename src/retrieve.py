"""Retrieval module: vector, BM25, RRF hybrid search, version filtering, and cross-encoder reranking."""

from __future__ import annotations

import pickle
import re
from pathlib import Path
from typing import Iterable, List, Optional, Tuple

import chromadb
from rank_bm25 import BM25Okapi
from sentence_transformers import CrossEncoder, SentenceTransformer

from src import config
from src.schemas import Chunk, Retrieved

_EMBEDDER: Optional[SentenceTransformer] = None
_RERANKER: Optional[CrossEncoder] = None
_CHROMA_COLLECTION = None
_BM25_CACHE: Optional[Tuple[BM25Okapi, List[Chunk]]] = None

_TOKEN_RE = re.compile(r"[A-Za-z0-9_./:-]+")
_VERSION_RE = re.compile(r"\b(?:fastapi\s+|v|version\s+)?(\d+\.\d+\.\d+)\b", re.IGNORECASE)


def _tokenize(text: str) -> List[str]:
    """Tokenize text while preserving code identifiers, flags, and dotted names."""
    return [t.lower() for t in _TOKEN_RE.findall(text)]


def _get_embedder() -> SentenceTransformer:
    global _EMBEDDER
    if _EMBEDDER is None:
        model_name = getattr(config, "EMBEDDING_MODEL", "BAAI/bge-small-en-v1.5")
        _EMBEDDER = SentenceTransformer(model_name)
    return _EMBEDDER


def _get_reranker() -> CrossEncoder:
    global _RERANKER
    if _RERANKER is None:
        _RERANKER = CrossEncoder(config.RERANKER_MODEL)
    return _RERANKER


def _get_collection():
    global _CHROMA_COLLECTION
    if _CHROMA_COLLECTION is None:
        client = chromadb.PersistentClient(path=str(config.CHROMA_DIR))
        collection_name = getattr(config, "CHROMA_COLLECTION", "fastapi_docs")
        _CHROMA_COLLECTION = client.get_or_create_collection(name=collection_name)
    return _CHROMA_COLLECTION


def _load_bm25_index(index_path: Path | None = None) -> Tuple[BM25Okapi, List[Chunk]]:
    """Load persisted BM25 index and aligned chunks from disk."""
    global _BM25_CACHE
    if _BM25_CACHE is not None and index_path is None:
        return _BM25_CACHE

    path = index_path or config.BM25_PATH
    if not path.exists():
        raise FileNotFoundError(
            f"BM25 index not found at {path}. Rebuild index with `python -m src.ingest --version <v> --rebuild`."
        )
    with path.open("rb") as f:
        data = pickle.load(f)

    bm25: BM25Okapi = data["bm25"]
    chunks: List[Chunk] = data["chunks"]
    if index_path is None:
        _BM25_CACHE = (bm25, chunks)
    return bm25, chunks


def reset_caches() -> None:
    """Clear in-memory model and index caches (useful in tests and sweeps)."""
    global _CHROMA_COLLECTION, _BM25_CACHE
    _CHROMA_COLLECTION = None
    _BM25_CACHE = None


def detect_version_in_query(query: str, available_versions: Iterable[str]) -> Optional[str]:
    """Detect an explicit doc version mentioned in a user query."""
    avail = set(available_versions)
    match = _VERSION_RE.search(query)
    if match and match.group(1) in avail:
        return match.group(1)
    if "latest" in query.lower() and "latest" in avail:
        return "latest"
    return None


def resolve_version(
    query: str,
    explicit_version: Optional[str],
    available_versions: Iterable[str],
) -> Tuple[str, bool]:
    """Return (effective_version, was_defaulted)."""
    if explicit_version:
        return explicit_version, False
    detected = detect_version_in_query(query, available_versions)
    if detected:
        return detected, False
    return config.DEFAULT_VERSION, True


def _metadata_to_chunk(chunk_id: str, text: str, meta: dict) -> Chunk:
    return Chunk(
        chunk_id=chunk_id,
        text=text,
        version=str(meta.get("version", "")),
        source_path=str(meta.get("source_path", "")),
        url=str(meta.get("url", "")),
        heading_path=str(meta.get("heading_path", "")),
        content_hash=str(meta.get("content_hash", "")),
        has_code=bool(meta.get("has_code", False)),
        token_count=int(meta.get("token_count", 0)),
    )


def vector_search(query: str, k: int = 5, version: Optional[str] = None) -> List[Retrieved]:
    """Semantic vector search over Chroma with optional strict version filter."""
    collection = _get_collection()
    embedder = _get_embedder()
    q_emb = embedder.encode([query], normalize_embeddings=True).tolist()

    where = {"version": version} if version else None
    res = collection.query(
        query_embeddings=q_emb,
        n_results=k,
        where=where,
        include=["documents", "metadatas", "distances"],
    )

    ids = res.get("ids", [[]])[0]
    docs = res.get("documents", [[]])[0]
    metas = res.get("metadatas", [[]])[0]
    dists = res.get("distances", [[]])[0]

    results: List[Retrieved] = []
    for cid, text, meta, dist in zip(ids, docs, metas, dists):
        # Convert L2/cosine distance to a higher-is-better similarity score
        score = float(1.0 - dist) if dist is not None else 0.0
        chunk = _metadata_to_chunk(cid, text, meta or {})
        results.append(Retrieved(chunk=chunk, score=score, source="vector"))
    return results


def bm25_search(query: str, k: int = 5, version: Optional[str] = None) -> List[Retrieved]:
    """Keyword BM25 search with strict version filtering."""
    bm25, chunks = _load_bm25_index()
    tokens = _tokenize(query)
    if not tokens:
        return []

    scores = bm25.get_scores(tokens)
    scored: List[Tuple[float, Chunk]] = []
    for score, chunk in zip(scores, chunks):
        if version and chunk.version != version:
            continue
        if score > 0:
            scored.append((float(score), chunk))

    scored.sort(key=lambda x: x[0], reverse=True)
    return [Retrieved(chunk=c, score=s, source="bm25") for s, c in scored[:k]]


def hybrid_search(
    query: str,
    k: int = 5,
    version: Optional[str] = None,
    candidate_k: Optional[int] = None,
    rrf_k: Optional[int] = None,
) -> List[Retrieved]:
    """Combine vector and BM25 rankings using Reciprocal Rank Fusion (RRF)."""
    cand_k = candidate_k or config.HYBRID_CANDIDATE_K
    k_const = rrf_k or config.RRF_K

    vec_results = vector_search(query, k=cand_k, version=version)
    bm25_results = bm25_search(query, k=cand_k, version=version)

    rrf_scores: dict[str, float] = {}
    chunk_map: dict[str, Chunk] = {}

    for rank, item in enumerate(vec_results, start=1):
        cid = item.chunk.chunk_id
        chunk_map[cid] = item.chunk
        rrf_scores[cid] = rrf_scores.get(cid, 0.0) + 1.0 / (k_const + rank)

    for rank, item in enumerate(bm25_results, start=1):
        cid = item.chunk.chunk_id
        chunk_map[cid] = item.chunk
        rrf_scores[cid] = rrf_scores.get(cid, 0.0) + 1.0 / (k_const + rank)

    ranked = sorted(rrf_scores.items(), key=lambda x: x[1], reverse=True)[:k]
    return [Retrieved(chunk=chunk_map[cid], score=float(score), source="fused") for cid, score in ranked]


def rerank(query: str, candidates: List[Retrieved], top_n: int = 5) -> List[Retrieved]:
    """Rerank retrieved candidates with a cross-encoder."""
    if not candidates:
        return []
    reranker = _get_reranker()
    pairs = [(query, c.chunk.text) for c in candidates]
    scores = reranker.predict(pairs)

    rescored = [
        Retrieved(chunk=cand.chunk, score=float(score), source="reranked")
        for cand, score in zip(candidates, scores)
    ]
    rescored.sort(key=lambda x: x.score, reverse=True)
    return rescored[:top_n]


def retrieve(
    query: str,
    mode: str = "hybrid_rerank",
    version: Optional[str] = None,
    top_k: Optional[int] = None,
    candidate_k: Optional[int] = None,
) -> List[Retrieved]:
    """Single entry point for retrieval.

    Modes:
      - 'vector': Chroma semantic search only
      - 'hybrid': Vector + BM25 fused with RRF
      - 'hybrid_rerank': Hybrid top candidates reranked with cross-encoder
    """
    k = top_k or config.TOP_K_DEFAULT
    cand_k = candidate_k or config.RERANK_CANDIDATE_K

    if mode == "vector":
        return vector_search(query, k=k, version=version)
    if mode == "hybrid":
        return hybrid_search(query, k=k, version=version, candidate_k=cand_k)
    if mode == "hybrid_rerank":
        candidates = hybrid_search(query, k=cand_k, version=version, candidate_k=cand_k)
        return rerank(query, candidates, top_n=k)

    raise ValueError(f"Unknown retrieval mode: {mode!r}. Expected 'vector', 'hybrid', or 'hybrid_rerank'.")