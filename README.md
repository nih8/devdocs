
# Version-Aware Developer Docs Assistant (RAG + Evals)

A local, version-aware FastAPI documentation assistant built with hybrid retrieval (BM25 + dense vector + RRF), cross-encoder reranking, strict citation validation, cost/reliability controls, and an automated evaluation harness.

## Problem
General-purpose LLM assistants hallucinate APIs, mix documentation across framework versions, and fail silently when retrieval confidence is low. This project grounds every answer in version-filtered docs, abstains when confidence is insufficient, and tracks retrieval/groundedness/cost metrics on every change.

## Architecture
```mermaid
flowchart TD
    Q[User Query] --> V[Version Resolver]
    V --> R{Retrieval Mode}
    R -->|vector| VEC[Dense Vector Index\nBAAI/bge-small-en-v1.5]
    R -->|hybrid| RRF[BM25 + Vector via RRF]
    R -->|hybrid_rerank| CE[Cross-Encoder Rerank\nms-marco-MiniLM-L-6-v2]
    VEC --> T{Confidence >= Threshold?}
    RRF --> T
    CE --> T
    T -->|No| ABS[Abstain without LLM call]
    T -->|Yes| GW[LLM Gateway\nretries, backoff, fallback, routing, cache, budget]
    GW --> ANS[Grounded Answer + Verified Citations]
    GW --> LOG[JSONL Query Log\nPII-redacted]
```

## Setup
```
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
# Add your GROQ_API_KEY in .env
```

## Usage
# Ask a question (offline HF cache optional)
```
$env:HF_HUB_OFFLINE="1"
python -m src.ask "How do I declare an optional query parameter?" --version 0.168.4 --mode hybrid_rerank

# Run evaluation harness
python -m evals.run_evals --mode hybrid_rerank --save-results --label "hybrid_rerank (dev)"

# Cost, latency (p50/p95), cache hit rate, and route distribution
python scripts\cost_report.py

# Run all unit & security tests (no paid API calls)
pytest -v
```

## Result

| Version | Recall@5 | MRR | Groundedness | Abstention acc. | False abstain | Cost/query | p50 latency |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| vector (dev) | 0.667 | 0.514 | 0.688 | 1.000 | 0.111 | $0.000000 | 1634ms |
| hybrid (dev) | 0.722 | 0.562 | 0.639 | 1.000 | 0.000 | $0.000638 | 1350ms |
| hybrid_rerank (dev) | 0.861 | 0.545 | 0.829 | 1.000 | 0.028 | $0.000573 | 1145ms |
| hybrid_rerank + routing + cache (dev) | 0.861 | 0.545 | 0.829 | 1.000 | 0.028 | $0.000000 | 1145ms |

## Design Decisions
Pure httpx gateway (src/gateway.py): Zero heavy SDK dependency; clean mockability via httpx.MockTransport for retries, backoff + jitter, fallback model, token budgets, GATEWAY_FAULT injection, and exact-match caching.

Mode-aware abstention thresholds: RRF scores, cross-encoder logits, and cosine similarities sit on incompatible scales, so each retrieval mode uses its own threshold before invoking the LLM.

Incremental re-indexing (src/incremental.py): Tracks SHA-256 content_hash per file so edits only re-chunk changed files and deletions drop stale chunks.

## Threat Model
Untrusted inputs: All indexed documentation (data/), user queries, and retrieved chunks are treated as untrusted data. Poisoned documents in data/poisoned/ are isolated in a separate test collection and never ingested into the main index.

Capabilities & limits (no lethal trifecta): The assistant is strictly read-only—no tool execution, no shell/filesystem write access, and no outbound HTTP actions beyond the configured LLM gateway.

Privacy: src/security.py:redact_pii strips emails, phone numbers, and API-key-like strings before writing to logs/*.jsonl.

Known limits: Regex-based PII redaction can miss unusual formats; prompt-injection resistance relies on prompt framing plus the absence of action tools.

## Limitations and Next steps
Evaluate final hybrid_rerank config once on the held-out split.

Expand incremental sync to update the live vector/BM25 index directly.

Add a GitHub Actions workflow to run pytest -v on every push.

