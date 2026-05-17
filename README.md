
# ClinIQ — Conversational Clinical Trial Search

> Type what you're looking for. ClinIQ finds the right trials.

ClinIQ is an AI-powered search system that lets clinical researchers find 
matching trials using plain English. A natural language query is parsed into 
structured filters by an LLM, matched against 800+ live trials using a 
two-stage retrieval pipeline, and returned with a conversational explanation.

**Live demo:** Coming Soon

---

## How it works

Multi-turn refinement is supported — each follow-up merges new constraints
with the existing session filters.

---

## Tech stack

| Layer | Technology |
|---|---|
| LLM | Groq API — LLaMA 3.3-70b-versatile |
| Embeddings | sentence-transformers all-MiniLM-L6-v2 |
| Vector search | pgvector (HNSW index) |
| Backend | Python, FastAPI |
| Database | PostgreSQL 16 |
| Frontend | Next.js 14, TypeScript, Tailwind CSS |
| Data source | ClinicalTrials.gov API v2 (800+ trials) |
| Deploy | Vercel + Railway | [**Coming Soon]

---

## Local setup

```bash
# 1. Start database
docker compose up db -d

# 2. Apply schema
docker exec -i cliniq-db psql -U postgres -d cliniq < 001_init.sql

# 3. Seed trials (~5 min)
cd backend && pip install -r requirements.txt
python scripts/ingest_trials.py

# 4. Start backend
uvicorn app.main:app --reload --port 8000

# 5. Start frontend
cd ../frontend && npm install && npm run dev
```

Or run everything at once:
```bash
docker compose up --build
```

---

## Future Direction
Building a bidirectaionl conversational conversational clinical trial system that will allow both researchers and participants search for the relevant studies to particiapts. The query will be done at real time on live database instead of the local records, cache the results and give the top matching results. [Unpublished Resarch Study - full version will be released  after publication]
