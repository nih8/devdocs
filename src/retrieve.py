"""Retrieval layer: Milestone 1 supports vector search only.

BM25, RRF hybrid fusion, and cross-encoder reranking are added in Milestone 3.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import chromadb

from src import config
from src.schemas import Chunk, RetrievalMode, Retrieved

BGE_QUERY_PREFIX = "Represent this sentence for searching relevant passages: "

_embedder_cache: dict[str, Any] = {}


def get_embedder(model_name: str | None = None) -> Any:
    """Load and cache the SentenceTransformer embedding model."""
    name = model_name or config.EMBEDDING_MODEL
    if name not in _embedder_cache:
        from sentence_transformers import SentenceTransformer

        _embedder_cache[name] = SentenceTransformer(name)
    return _embedder_cache[name]


def embed_query(query: str, model_name: str | None = None) -> list[float]:
    """Encode a search query with the BGE retrieval prefix when using BGE models."""
    name = model_name or config.EMBEDDING_MODEL
    embedder = get_embedder(name)
    text = f"{BGE_QUERY_PREFIX}{query}" if "bge" in name.lower() else query
    vec = embedder.encode([text], normalize_embeddings=True)[0]
    return vec.tolist()


def get_collection(
    chroma_dir: Path | None = None,
    collection_name: str | None = None,
) -> chromadb.Collection:
    """Open (or create) the persistent Chroma collection."""
    target_dir = chroma_dir or config.CHROMA_DIR
    target_dir.mkdir(parents=True, exist_ok=True)
    client = chromadb.PersistentClient(path=str(target_dir))
    return client.get_or_create_collection(
        name=collection_name or config.CHROMA_COLLECTION,
        metadata={"hnsw:space": "cosine"},
    )


def _metadata_to_chunk(chunk_id: str, text: str, meta: dict[str, Any]) -> Chunk:
    """Reconstruct a ``Chunk`` object from Chroma query output."""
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


def vector_search(
    query: str,
    k: int = config.FINAL_TOP_K,
    version: str | None = None,
    *,
    chroma_dir: Path | None = None,
    collection_name: str | None = None,
) -> list[Retrieved]:
    """Run cosine-similarity vector search filtered to a single doc version."""
    resolved_version = config.resolve_version(version)
    collection = get_collection(chroma_dir=chroma_dir, collection_name=collection_name)
    if collection.count() == 0:
        return []

    query_vec = embed_query(query)
    results = collection.query(
        query_embeddings=[query_vec],
        n_results=k,
        where={"version": resolved_version},
        include=["documents", "metadatas", "distances"],
    )

    ids = (results.get("ids") or [[]])[0]
    docs = (results.get("documents") or [[]])[0]
    metas = (results.get("metadatas") or [[]])[0]
    dists = (results.get("distances") or [[]])[0]

    retrieved: list[Retrieved] = []
    for chunk_id, text, meta, dist in zip(ids, docs, metas, dists):
        similarity = 1.0 - float(dist)
        chunk = _metadata_to_chunk(chunk_id, text, meta or {})
        retrieved.append(Retrieved(chunk=chunk, score=similarity, source="vector"))
    return retrieved


def retrieve(
    query: str,
    mode: RetrievalMode = "vector",
    version: str | None = None,
    top_k: int = config.FINAL_TOP_K,
    *,
    chroma_dir: Path | None = None,
    collection_name: str | None = None,
) -> list[Retrieved]:
    """Single entry point for retrieval across modes.

    In Milestone 1 only ``mode="vector"`` is implemented.
    """
    if mode != "vector":
        raise NotImplementedError(
            f"Retrieval mode '{mode}' is not implemented yet (scheduled for Milestone 3)."
        )
    return vector_search(
        query=query,
        k=top_k,
        version=version,
        chroma_dir=chroma_dir,
        collection_name=collection_name,
    )
