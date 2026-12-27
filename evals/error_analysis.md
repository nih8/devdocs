# Error Analysis

Reviewed failure traces from `logs/queries.jsonl` alongside dev-set evaluation runs (Vector baseline, Hybrid RRF, Hybrid + Cross-Encoder Rerank).

## Summary of Logged Errors (`logs/queries.jsonl`)
- **HTTP 429 (TPM Rate Limit):** Majority of errors (`8000 TPM` limit on `openai/gpt-oss-20b` hit during uncached eval bursts; requests ranged ~1.4k–5.3k tokens each).
- **HTTP 400 (`json_validate_failed`):** 2 occurrences on `"How do I define a JSON request body schema in FastAPI?"`.
- **Network / Fault Injection:** 2 DNS transport errors (`getaddrinfo failed`) + 1 intentional `GATEWAY_FAULT=timeout` test.

## Top 3 Failure Categories & Fixes

### 1. Rate Limiting (HTTP 429 TPM bursts)
- **Root cause:** Running 40-question evals back-to-back exceeded Groq's 8,000 tokens-per-minute limit on `openai/gpt-oss-20b` before retries/caching were in place.
- **Fix applied:** Added exponential backoff + jitter retries, fallback model switching, optional exact-match disk caching (`DEVDOCS_GATEWAY_CACHE=1`), and eval-level caching in `src/gateway.py` and `evals/run_evals.py`.

### 2. Strict JSON Output Validation Failure (`HTTP 400 json_validate_failed`)
- **Root cause:** On long/code-heavy answers (e.g., defining a JSON request body schema in FastAPI), Groq's `response_format={"type": "json_object"}` occasionally rejected the generated payload with HTTP 400, which is non-retryable.
- **Fix / Mitigation:** Keep prompts concise with explicit JSON schema instructions and consider retrying once with `json_mode=False` + safe local JSON parsing when `json_validate_failed` occurs.

### 3. Retrieval Noise & Score-Scale Abstention Mismatch
- **Root cause:** Un-reranked Hybrid RRF lowered Groundedness (`0.688 → 0.639`) due to keyword-adjacent chunks, and applying a vector cosine threshold to RRF scores (`~0.015–0.033`) or Cross-Encoder logits (negative values) caused false abstentions.
- **Fix applied:** Added Cross-Encoder reranking (`cross-encoder/ms-marco-MiniLM-L-6-v2`) and mode-aware abstention thresholds (`0.015` for `fused`, `-2.0` for `reranked`). Result: Recall@5 **`0.861`**, Groundedness **`0.829`**, False abstain **`0.028`**.