# Evaluation Results

All figures below come from real eval runs (`python -m evals.run_evals`).

| Version | Recall@5 | MRR | Groundedness | Abstention acc. | False abstain | Cost/query | p50 latency |
|---|---|---|---|---|---|---|---|
| M2 baseline (vector) | 0.667 | 0.514 | 0.688 | 1.000 | 0.111 | $0.000472 | 1634ms |
| hybrid (dev) | 0.722 | 0.562 | — | 1.000 | 1.000 | $0.000000 | 0ms |
| hybrid (dev) | 0.722 | 0.562 | 0.639 | 1.000 | 0.000 | $0.000638 | 1350ms |
| hybrid_rerank + routing (dev) | 0.861 | 0.545 | 0.829 | 1.000 | 0.028 | $0.000000 | 1145ms |
| hybrid_rerank + routing + cache (dev) | 0.861 | 0.545 | 0.829 | 1.000 | 0.028 | $0.000000 | 1145ms |
