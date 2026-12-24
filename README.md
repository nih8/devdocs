# Version-Aware Developer Docs Assistant (RAG + Evals)

A CLI RAG assistant that answers questions about the FastAPI documentation across two tagged versions, cites exact chunks, abstains when sources do not support an answer, and logs tokens, cost, and latency.

> **Status:** Milestone 0 (setup) in progress. Full usage docs, architecture diagram, and measured evaluation results will be added in later milestones.

## Quick start (Milestone 0)

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env   # then add your GROQ_API_KEY
python -c "import src.config; print('Config OK')"
python scripts/fetch_docs.py --versions 0.99.1 0.168.4
python scripts/list_docs.py
```
