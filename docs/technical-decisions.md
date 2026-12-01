# Technical Decisions & Trade-offs

1. **OpenAI-Compatible Provider Abstraction:** Instead of coupling to a single vendor SDK, `OpenAICompatibleProvider` uses `httpx.AsyncClient` against `/chat/completions`, enabling OpenAI, OpenRouter, Together, Groq, and local vLLM/Ollama servers with zero vendor lock-in.
2. **SQLite Local + PostgreSQL Production:** SQLAlchemy 2.0 + Alembic allows instant zero-setup local development on SQLite while deploying cleanly to PostgreSQL via Docker Compose.
3. **In-Process Evaluation Execution:** Keeping evaluation runs synchronous/async in FastAPI avoids requiring Redis/Celery for local setup, at the trade-off of holding the HTTP request open for large datasets. Adding a background worker queue is straightforward because `EvaluationRun` already tracks `status`, `total_cases`, and `completed_cases`.
4. **Demo Isolation (`is_demo`):** All seeded data is explicitly tagged `is_demo=True`, surfaced with `DEMO` badges in the UI, and filterable in Analytics and Trace Explorer.
