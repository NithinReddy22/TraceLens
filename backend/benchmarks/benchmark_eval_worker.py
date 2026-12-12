"""Reproducible performance benchmark for TraceLens async evaluation workers & recovery.

Run from TraceLens/backend:
    python -m benchmarks.benchmark_eval_worker
"""

import asyncio
import json
import tempfile
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.database import Base
from app.models import (
    Dataset,
    DatasetTestCase,
    EvaluationJob,
    EvaluationResult,
    EvaluationRun,
    Project,
    Prompt,
    PromptVersion,
)
from app.providers.base import LLMProvider, ProviderResponse
from app.services import worker as worker_mod
from app.services.worker import EvaluationWorkerPool, enqueue_evaluation_job


class LatencySimulatedProvider(LLMProvider):
    """Simulates realistic network/LLM latency without external API calls."""

    def __init__(self, latency_ms: float = 50.0) -> None:
        self.name = "bench-sim"
        self.latency_ms = latency_ms

    async def generate(
        self,
        *,
        model: str,
        system_prompt: str,
        user_prompt: str,
        temperature: float = 0.2,
        max_tokens: int = 512,
    ) -> ProviderResponse:
        await asyncio.sleep(self.latency_ms / 1000.0)
        return ProviderResponse(
            text="Simulated benchmark response covering expected concept.",
            input_tokens=42,
            output_tokens=18,
            latency_ms=self.latency_ms,
            model_name=model,
            provider_name=self.name,
            attempts=1,
        )

    async def stream(self, *, model: str, system_prompt: str, user_prompt: str, temperature: float = 0.2, max_tokens: int = 512):
        yield "Simulated benchmark response"


def _setup_db(tmp_dir: Path, num_cases: int):
    db_path = tmp_dir / "bench.db"
    engine = create_engine(f"sqlite:///{db_path}", connect_args={"check_same_thread": False})
    SessionFactory = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
    Base.metadata.create_all(bind=engine)

    db = SessionFactory()
    project = Project(name="Bench Workspace", description="", is_demo=True)
    db.add(project)
    db.flush()

    prompt = Prompt(project_id=project.id, name="Bench Prompt", description="")
    db.add(prompt)
    db.flush()

    pv = PromptVersion(
        prompt_id=prompt.id,
        version_number=1,
        system_prompt="Answer accurately.",
        user_template="Question: {input}",
        model_name="gpt-4o-mini",
        temperature=0.0,
        max_tokens=128,
    )
    db.add(pv)

    ds = Dataset(project_id=project.id, name="Bench Dataset", description="")
    db.add(ds)
    db.flush()

    cases = []
    for i in range(num_cases):
        tc = DatasetTestCase(
            dataset_id=ds.id,
            input_prompt=f"Benchmark prompt {i}",
            expected_answer="expected concept",
            tags=["bench"],
            expected_json_keys=[],
        )
        db.add(tc)
        cases.append(tc)

    db.commit()
    db.refresh(pv)
    db.refresh(ds)
    _ = list(ds.test_cases)
    db.close()
    return engine, SessionFactory, project, pv, ds, cases


async def run_benchmarks(num_cases: int = 40, simulated_latency_ms: float = 50.0) -> dict:
    orig_resolve = worker_mod.resolve_provider
    sim_provider = LatencySimulatedProvider(latency_ms=simulated_latency_ms)
    worker_mod.resolve_provider = lambda _db, _pid: (sim_provider, "bench-sim", True)

    results = []
    try:
        for concurrency in (1, 4, 8, 16):
            with tempfile.TemporaryDirectory() as tmp:
                engine, SessionFactory, project, pv, ds, _ = _setup_db(Path(tmp), num_cases)
                try:
                    db = SessionFactory()
                    ds_bound = db.query(Dataset).filter(Dataset.id == ds.id).first()
                    pv_bound = db.query(PromptVersion).filter(PromptVersion.id == pv.id).first()
                    job = enqueue_evaluation_job(
                        db,
                        project_id=project.id,
                        name=f"Bench c={concurrency}",
                        prompt_version=pv_bound,
                        dataset=ds_bound,
                        provider_id=None,
                        model_name="gpt-4o-mini",
                        is_demo=True,
                        use_llm_judge=False,
                        concurrency=concurrency,
                    )
                    db.close()

                    pool = EvaluationWorkerPool(SessionFactory, lease_seconds=60.0)
                    t0 = time.perf_counter()
                    finished = await pool.run_once()
                    wall_ms = round((time.perf_counter() - t0) * 1000.0, 2)
                    throughput = round(num_cases / (wall_ms / 1000.0), 2)
                    results.append(
                        {
                            "mode": "sequential (c=1)" if concurrency == 1 else f"async worker (c={concurrency})",
                            "concurrency": concurrency,
                            "cases": num_cases,
                            "wall_time_ms": wall_ms,
                            "throughput_cases_per_sec": throughput,
                            "p50_case_ms": finished.metrics_json.get("p50_case_ms", 0.0),
                            "p95_case_ms": finished.metrics_json.get("p95_case_ms", 0.0),
                        }
                    )
                finally:
                    engine.dispose()

        seq_wall = results[0]["wall_time_ms"]
        for row in results:
            row["speedup_vs_seq"] = round(seq_wall / row["wall_time_ms"], 2)

        # Crash-recovery benchmark (20/40 pre-completed, lease expired, resume at c=8)
        with tempfile.TemporaryDirectory() as tmp:
            engine, SessionFactory, project, pv, ds, cases = _setup_db(Path(tmp), num_cases)
            db = SessionFactory()
            run = EvaluationRun(
                project_id=project.id,
                name="Crash Recovery Bench",
                prompt_version_id=pv.id,
                dataset_id=ds.id,
                model_name="gpt-4o-mini",
                use_llm_judge=False,
                status="running",
                total_cases=num_cases,
                completed_cases=num_cases // 2,
                is_demo=True,
            )
            db.add(run)
            db.flush()
            for tc in cases[: num_cases // 2]:
                db.add(
                    EvaluationResult(
                        run_id=run.id,
                        test_case_id=tc.id,
                        actual_output="checkpointed",
                        deterministic_score=85.0,
                        judge_status="skipped",
                        passed=True,
                    )
                )
            expired = datetime.now(timezone.utc) - timedelta(seconds=60)
            job = EvaluationJob(
                run_id=run.id,
                status="running",
                worker_id="crashed-worker",
                attempt=1,
                max_attempts=3,
                concurrency=8,
                heartbeat_at=expired,
                lease_expires_at=expired,
                metrics_json={"recovery_count": 0},
            )
            db.add(job)
            db.commit()
            run_id = run.id
            db.close()

            pool = EvaluationWorkerPool(SessionFactory, lease_seconds=60.0)
            t0 = time.perf_counter()
            recovered_job = await pool.run_once()
            recovery_ms = round((time.perf_counter() - t0) * 1000.0, 2)

            vdb = SessionFactory()
            total_persisted = vdb.query(EvaluationResult).filter(EvaluationResult.run_id == run_id).count()
            vdb.close()
            engine.dispose()

            recovery_summary = {
                "total_cases": num_cases,
                "resumed_from_cases": recovered_job.metrics_json.get("resumed_from_cases"),
                "executed_remaining_cases": recovered_job.metrics_json.get("executed_cases"),
                "recovery_wall_time_ms": recovery_ms,
                "final_persisted_results": total_persisted,
                "duplicate_results": total_persisted - num_cases,
            }
    finally:
        worker_mod.resolve_provider = orig_resolve

    return {
        "config": {"num_cases": num_cases, "simulated_llm_latency_ms": simulated_latency_ms},
        "throughput_benchmarks": results,
        "crash_recovery_benchmark": recovery_summary,
    }


if __name__ == "__main__":
    report = asyncio.run(run_benchmarks())
    print(json.dumps(report, indent=2))
