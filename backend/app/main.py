import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import get_settings
from app.database import Base, SessionLocal, engine
from app.routers import analytics, datasets, evaluations, playground, prompts, settings as settings_router, traces
from app.services.seed import seed_demo_data
from app.services.worker import EvaluationWorkerPool, recover_stale_jobs

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    Base.metadata.create_all(bind=engine)
    settings = get_settings()
    db = SessionLocal()
    try:
        seed_demo_data(db)
        recover_stale_jobs(db)
    finally:
        db.close()

    worker: EvaluationWorkerPool | None = None
    if settings.worker_enabled:
        worker = EvaluationWorkerPool(
            SessionLocal,
            poll_interval_seconds=settings.worker_poll_interval_seconds,
            lease_seconds=settings.worker_lease_seconds,
        )
        worker.start()
    _app.state.eval_worker = worker
    try:
        yield
    finally:
        if worker is not None:
            await worker.stop()


app_settings = get_settings()
app = FastAPI(
    title="TraceLens API",
    description="LLM Experimentation, Evaluation, and Observability Platform",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=app_settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/api/health", tags=["Health"])
def health():
    return {"status": "ok", "service": "tracelens"}


app.include_router(prompts.router)
app.include_router(datasets.router)
app.include_router(playground.router)
app.include_router(evaluations.router)
app.include_router(traces.router)
app.include_router(analytics.router)
app.include_router(settings_router.router)
