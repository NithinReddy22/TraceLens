# TraceLens Architecture

## Overview
TraceLens separates concerns into three layers:
1. **Presentation Layer (`frontend/`):** React 18 + TypeScript + Vite SPA styled with Tailwind CSS, communicating over REST/SSE with the FastAPI backend.
2. **Application & Evaluation Layer (`backend/app/`):**
   - `routers/`: REST endpoints for Prompts, Datasets, Playground, Evaluations, Traces, Analytics, and Settings.
   - `providers/`: `LLMProvider` abstract interface with `OpenAICompatibleProvider` (async `httpx`, exponential backoff retries for transient 429/5xx/timeouts, strict non-retry for 401/400) and `MockLLMProvider`.
   - `services/`: Deterministic evaluator, Pydantic-validated LLM-as-a-judge, configurable pricing calculator, and demo data seeder.
3. **Persistence Layer (`models.py`, `alembic/`):** 11 relational SQLAlchemy models with UUID primary keys, foreign key cascades, and indexes on `(model_name, status, created_at)` and `(status, created_at)`.

## Security Boundaries
- Provider API keys are encrypted at rest via `security.py` using `TRACELENS_SECRET_KEY` and are never returned in API responses (only masked `sk-a...1234`).
- Optional PII/secret redaction strips API keys and email addresses before persisting trace payloads.
