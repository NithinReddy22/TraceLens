import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import get_settings
from app.database import Base, SessionLocal, engine
from app.routers import analytics, datasets, evaluations, playground, prompts, settings as settings_router, traces
from app.services.seed import seed_demo_data

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        seed_demo_data(db)
    finally:
        db.close()
    yield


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
