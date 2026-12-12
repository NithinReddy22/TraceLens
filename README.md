# TraceLens — LLM Evaluation & Observability Platform

TraceLens is a full-stack LLM experimentation, automated evaluation, and observability platform built with **FastAPI**, **SQLAlchemy + Alembic**, **React + TypeScript + Tailwind CSS**, and an **OpenAI-compatible provider layer**.

## Architecture

```
+------------------------+       HTTP / SSE        +---------------------------+
|  React + TS + Vite UI  | <---------------------> |   FastAPI Backend (:8000) |
|  (9 Developer Pages)   |                         |   - Playground & Stream   |
+------------------------+                         |   - Prompt Versioning     |
                                                   |   - Eval Engine & Judge   |
                                                   |   - Trace & Analytics API |
                                                   +-------------+-------------+
                                                                 |
                       +-----------------------------------------+-----------------------------------------+
                       |                                                                                   |
                       v                                                                                   v
         +-------------+-------------+                                                       +-------------+-------------+
         |  SQLite / PostgreSQL DB   |                                                       |  LLM Provider Abstraction |
         |  (11 Relational Models)   |                                                       |  - OpenAI-Compatible API  |
         +---------------------------+                                                       |  - MockLLMProvider (Demo) |
                                                                                             +---------------------------+
```

## Key Features
- **LLM Playground:** System/user prompts, temperature/max_tokens, streaming SSE, latency/token/cost readout, and saving as prompt versions.
- **Prompt Management & Versioning:** Immutable numbered revisions, side-by-side diff, and 1-click restore.
- **Evaluation Datasets:** Manual test cases, CSV import/export, dataset revision tracking, and pre-seeded demo suite.
- **Automated Evaluation Engine:** Deterministic metrics (exact match, keyword coverage, JSON schema validation, completeness) separated clearly from Pydantic-validated **LLM-as-a-judge** scores (correctness, relevance, groundedness, instruction following, hallucination risk).
- **Async Evaluation Workers & Persistent Job Tracking:** DB-backed `EvaluationJob` queue with optimistic job claiming, bounded `asyncio.Semaphore` concurrency, lease heartbeats, cancellation/retry endpoints, and automatic crash recovery from per-case checkpoints.
- **Experiment Comparison:** Side-by-side comparison across models, prompt versions, or temperatures with winner summary.
- **LLM Observability:** Every execution persists a trace (`request_id`, spans, tokens, latency, estimated cost, error classification) with searchable/filterable Trace Explorer.
- **Cost & Performance Analytics:** Persisted total calls, estimated spend, avg/P50/P95 latency, success/failure rates, and configurable per-1M-token pricing.
- **Demo Mode:** Pre-seeded simulated workspace (`is_demo=True` clearly labelled) works immediately without an API key.

## Local Setup

### 1. Backend
```bash
cd backend
python -m venv .venv
# Windows: .venv\Scripts\activate  |  macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
alembic upgrade head
uvicorn app.main:app --reload --port 8000
```
OpenAPI/Swagger docs: `http://127.0.0.1:8000/docs`

### 2. Frontend
```bash
cd frontend
npm install
npm run dev
```
Open `http://localhost:5173`

## Docker Setup
```bash
cp .env.example .env
docker compose up --build
```

## Configuring a Real LLM Provider
1. Go to **Settings** in the UI (or set `OPENAI_API_KEY` in `.env`).
2. Add an `openai_compatible` provider with your Base URL (OpenAI, OpenRouter, Together, vLLM, etc.) and API key.
3. API keys are encrypted server-side using `TRACELENS_SECRET_KEY` and are never returned in plaintext to the browser.

## Running Automated Tests
```bash
# Backend (Pytest)
cd backend
pytest -v

# Frontend (Vitest)
cd frontend
npm test
```

## Documentation
- [Architecture](docs/architecture.md)
- [Evaluation Methodology](docs/evaluation-methodology.md)
- [Cost and Latency](docs/cost-and-latency.md)
- [Technical Decisions](docs/technical-decisions.md)
- [Async Worker Benchmarks](docs/benchmarks.md)

## Known Limitations
- Single-user local workspace (schema is structured for future multi-tenant auth).
- Token counts rely on provider `usage` metadata (or word-based estimates in Mock mode).

## Roadmap
- Multi-user RBAC & workspace API keys
- Prompt-injection & PII classifier guardrails
