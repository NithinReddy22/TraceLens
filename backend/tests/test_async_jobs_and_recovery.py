from datetime import datetime, timedelta, timezone

import pytest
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
from app.services.worker import EvaluationWorkerPool, recover_stale_jobs


def _seed_eval_fixture(db, num_cases: int = 5):
    project = Project(name="Async Test Workspace", description="", is_demo=False)
    db.add(project)
    db.flush()

    prompt = Prompt(project_id=project.id, name="Test Prompt", description="")
    db.add(prompt)
    db.flush()

    pv = PromptVersion(
        prompt_id=prompt.id,
        version_number=1,
        system_prompt="Be concise.",
        user_template="Answer: {input}",
        model_name="gpt-4o-mini",
        temperature=0.0,
        max_tokens=128,
    )
    db.add(pv)

    ds = Dataset(project_id=project.id, name="Async Bench Suite", description="")
    db.add(ds)
    db.flush()

    cases = []
    for i in range(num_cases):
        tc = DatasetTestCase(
            dataset_id=ds.id,
            input_prompt=f"Explain concept {i}",
            expected_answer=f"concept {i}",
            tags=["async-test"],
            expected_json_keys=[],
        )
        db.add(tc)
        cases.append(tc)

    db.commit()
    db.refresh(pv)
    db.refresh(ds)
    return project, pv, ds, cases


@pytest.mark.asyncio
async def test_async_job_enqueue_and_worker_execution(client, db_session):
    _, pv, ds, cases = _seed_eval_fixture(db_session, num_cases=6)

    resp = client.post(
        "/api/evaluations/async",
        json={
            "name": "Async Batch Run",
            "prompt_version_id": pv.id,
            "dataset_id": ds.id,
            "model_name": "gpt-4o-mini",
            "use_llm_judge": False,
            "concurrency": 3,
        },
    )
    assert resp.status_code == 202
    job_data = resp.json()
    assert job_data["status"] == "queued"
    assert job_data["concurrency"] == 3

    bind = db_session.get_bind()
    SessionFactory = sessionmaker(bind=bind, autoflush=False, autocommit=False, expire_on_commit=False)
    worker = EvaluationWorkerPool(SessionFactory, lease_seconds=30.0)
    processed = await worker.run_once()

    assert processed is not None
    assert processed.status == "completed"
    assert processed.metrics_json["executed_cases"] == 6
    assert processed.metrics_json["resumed_from_cases"] == 0
    assert processed.metrics_json["throughput_cases_per_sec"] > 0

    run_resp = client.get(f"/api/evaluations/{job_data['run_id']}")
    assert run_resp.status_code == 200
    run_data = run_resp.json()
    assert run_data["status"] == "completed"
    assert run_data["completed_cases"] == 6
    assert len(run_data["results"]) == 6
    assert run_data["job"]["status"] == "completed"


@pytest.mark.asyncio
async def test_stale_lease_recovery_resumes_from_checkpoint_without_duplicates(tmp_path):
    db_file = tmp_path / "recovery.db"
    engine = create_engine(f"sqlite:///{db_file}", connect_args={"check_same_thread": False})
    SessionFactory = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
    Base.metadata.create_all(bind=engine)

    db = SessionFactory()
    try:
        project, pv, ds, cases = _seed_eval_fixture(db, num_cases=5)

        # Simulate a crashed run that persisted 2/5 results before dying
        run = EvaluationRun(
            project_id=project.id,
            name="Crashed Run",
            prompt_version_id=pv.id,
            dataset_id=ds.id,
            model_name="gpt-4o-mini",
            use_llm_judge=False,
            status="running",
            total_cases=5,
            completed_cases=2,
            is_demo=True,
        )
        db.add(run)
        db.flush()

        for tc in cases[:2]:
            db.add(
                EvaluationResult(
                    run_id=run.id,
                    test_case_id=tc.id,
                    actual_output="pre-crash output",
                    deterministic_score=80.0,
                    judge_status="skipped",
                    passed=True,
                )
            )

        expired_time = datetime.now(timezone.utc) - timedelta(seconds=60)
        job = EvaluationJob(
            run_id=run.id,
            status="running",
            worker_id="dead-worker-1",
            attempt=1,
            max_attempts=3,
            concurrency=2,
            heartbeat_at=expired_time,
            lease_expires_at=expired_time,
            metrics_json={"recovery_count": 0},
        )
        db.add(job)
        db.commit()
        job_id = job.id
        run_id = run.id
    finally:
        db.close()

    worker = EvaluationWorkerPool(SessionFactory, lease_seconds=30.0)
    resumed = await worker.run_once()

    assert resumed is not None
    assert resumed.id == job_id
    assert resumed.status == "completed"
    assert resumed.attempt == 2
    assert resumed.metrics_json["recovery_count"] == 1
    assert resumed.metrics_json["resumed_from_cases"] == 2
    assert resumed.metrics_json["executed_cases"] == 3

    verify_db = SessionFactory()
    try:
        results = verify_db.query(EvaluationResult).filter(EvaluationResult.run_id == run_id).all()
        assert len(results) == 5
        assert len({r.test_case_id for r in results}) == 5
        final_run = verify_db.query(EvaluationRun).filter(EvaluationRun.id == run_id).first()
        assert final_run.status == "completed"
        assert final_run.completed_cases == 5
    finally:
        verify_db.close()
        engine.dispose()


def test_max_attempts_exhaustion_marks_job_failed(db_session):
    project, pv, ds, _ = _seed_eval_fixture(db_session, num_cases=2)
    run = EvaluationRun(
        project_id=project.id,
        name="Exhausted Run",
        prompt_version_id=pv.id,
        dataset_id=ds.id,
        model_name="gpt-4o-mini",
        status="running",
        total_cases=2,
    )
    db_session.add(run)
    db_session.flush()

    expired = datetime.now(timezone.utc) - timedelta(seconds=10)
    job = EvaluationJob(
        run_id=run.id,
        status="running",
        worker_id="dead-worker",
        attempt=3,
        max_attempts=3,
        lease_expires_at=expired,
    )
    db_session.add(job)
    db_session.commit()

    recovered = recover_stale_jobs(db_session)
    assert recovered == []
    db_session.refresh(job)
    db_session.refresh(run)
    assert job.status == "failed"
    assert run.status == "failed"
    assert "Max recovery attempts" in (job.last_error or "")


@pytest.mark.asyncio
async def test_cancel_and_retry_job(client, db_session):
    _, pv, ds, _ = _seed_eval_fixture(db_session, num_cases=3)
    resp = client.post(
        "/api/evaluations/async",
        json={
            "name": "Cancellable Run",
            "prompt_version_id": pv.id,
            "dataset_id": ds.id,
            "model_name": "gpt-4o-mini",
            "use_llm_judge": False,
        },
    )
    assert resp.status_code == 202
    job_id = resp.json()["id"]

    cancel_resp = client.post(f"/api/evaluations/jobs/{job_id}/cancel")
    assert cancel_resp.status_code == 200
    assert cancel_resp.json()["status"] == "cancelled"

    bind = db_session.get_bind()
    SessionFactory = sessionmaker(bind=bind, autoflush=False, autocommit=False, expire_on_commit=False)
    worker = EvaluationWorkerPool(SessionFactory)
    assert await worker.run_once() is None

    retry_resp = client.post(f"/api/evaluations/jobs/{job_id}/retry")
    assert retry_resp.status_code == 200
    assert retry_resp.json()["status"] == "queued"

    completed = await worker.run_once()
    assert completed is not None
    assert completed.status == "completed"
