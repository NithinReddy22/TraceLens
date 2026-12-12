import asyncio
import logging
import time
import uuid
from datetime import datetime, timedelta, timezone
from typing import Callable

from sqlalchemy.orm import Session, joinedload

from app.config import get_settings
from app.models import (
    Dataset,
    DatasetTestCase,
    EvaluationJob,
    EvaluationResult,
    EvaluationRun,
    ExecutionTrace,
    ModelExecution,
    PromptVersion,
)
from app.providers.base import LLMProvider, ProviderError
from app.security import sanitize_text
from app.services.evaluator import evaluate_deterministic, evaluate_with_llm_judge
from app.services.pricing import estimate_cost_usd
from app.services.runner import render_user_prompt, resolve_provider

logger = logging.getLogger(__name__)


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _as_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


def _percentile(values: list[float], pct: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    idx = int(round((pct / 100.0) * (len(ordered) - 1)))
    return round(ordered[max(0, min(idx, len(ordered) - 1))], 2)


def enqueue_evaluation_job(
    db: Session,
    *,
    project_id: str,
    name: str,
    prompt_version: PromptVersion,
    dataset: Dataset,
    provider_id: str | None,
    model_name: str,
    is_demo: bool,
    use_llm_judge: bool = False,
    judge_provider_id: str | None = None,
    judge_model_name: str | None = None,
    concurrency: int | None = None,
    max_attempts: int | None = None,
) -> EvaluationJob:
    """Persist a queued EvaluationRun and its tracked EvaluationJob."""
    settings = get_settings()
    run = EvaluationRun(
        project_id=project_id,
        name=name,
        prompt_version_id=prompt_version.id,
        dataset_id=dataset.id,
        provider_id=provider_id,
        model_name=model_name,
        use_llm_judge=use_llm_judge,
        judge_provider_id=judge_provider_id if use_llm_judge else None,
        judge_model_name=judge_model_name if use_llm_judge else None,
        status="queued",
        total_cases=len(dataset.test_cases),
        is_demo=is_demo,
    )
    db.add(run)
    db.flush()

    job = EvaluationJob(
        run_id=run.id,
        status="queued",
        concurrency=concurrency or settings.worker_concurrency,
        max_attempts=max_attempts or settings.worker_max_attempts,
        metrics_json={"recovery_count": 0},
    )
    db.add(job)
    db.commit()
    db.refresh(job)
    return job


def recover_stale_jobs(db: Session, *, now: datetime | None = None) -> list[str]:
    """Reclaim jobs whose worker lease expired; fail them if max_attempts is exhausted."""
    current = now or _utcnow()
    running_jobs = db.query(EvaluationJob).filter(EvaluationJob.status == "running").all()
    recovered_ids: list[str] = []

    for job in running_jobs:
        lease_exp = _as_utc(job.lease_expires_at)
        if lease_exp is not None and lease_exp > current:
            continue

        run = db.query(EvaluationRun).filter(EvaluationRun.id == job.run_id).first()
        metrics = dict(job.metrics_json or {})
        if job.attempt < job.max_attempts:
            metrics["recovery_count"] = int(metrics.get("recovery_count", 0)) + 1
            job.status = "queued"
            job.worker_id = None
            job.lease_expires_at = None
            job.last_error = "Recovered from expired worker lease"
            job.metrics_json = metrics
            if run:
                run.status = "queued"
            recovered_ids.append(job.id)
        else:
            job.status = "failed"
            job.worker_id = None
            job.lease_expires_at = None
            job.finished_at = current
            job.last_error = f"Max recovery attempts ({job.max_attempts}) exceeded"
            job.metrics_json = metrics
            if run:
                run.status = "failed"
                run.completed_at = current

    if running_jobs:
        db.commit()
    return recovered_ids


def claim_next_job(db: Session, *, worker_id: str, lease_seconds: float) -> EvaluationJob | None:
    """Atomically claim the oldest queued job using an optimistic status update."""
    candidate = (
        db.query(EvaluationJob)
        .filter(EvaluationJob.status == "queued")
        .order_by(EvaluationJob.created_at.asc())
        .first()
    )
    if not candidate:
        return None

    now = _utcnow()
    lease_until = now + timedelta(seconds=lease_seconds)
    updated = (
        db.query(EvaluationJob)
        .filter(EvaluationJob.id == candidate.id, EvaluationJob.status == "queued")
        .update(
            {
                EvaluationJob.status: "running",
                EvaluationJob.worker_id: worker_id,
                EvaluationJob.attempt: candidate.attempt + 1,
                EvaluationJob.heartbeat_at: now,
                EvaluationJob.lease_expires_at: lease_until,
                EvaluationJob.started_at: candidate.started_at or now,
                EvaluationJob.updated_at: now,
            },
            synchronize_session=False,
        )
    )
    db.commit()
    if updated == 0:
        return None

    job = db.query(EvaluationJob).filter(EvaluationJob.id == candidate.id).first()
    if job:
        run = db.query(EvaluationRun).filter(EvaluationRun.id == job.run_id).first()
        if run and run.status != "running":
            run.status = "running"
            db.commit()
    return job


def _recompute_run_aggregates(db: Session, run: EvaluationRun) -> None:
    """Recompute run-level summary metrics from all persisted EvaluationResult rows."""
    results = (
        db.query(EvaluationResult)
        .options(joinedload(EvaluationResult.execution))
        .filter(EvaluationResult.run_id == run.id)
        .all()
    )
    completed = sum(1 for r in results if r.execution is None or r.execution.status == "success")
    failed = len(results) - completed
    det_scores = [r.deterministic_score for r in results if r.execution is None or r.execution.status == "success"]
    judge_scores = [r.judge_overall_score for r in results if r.judge_overall_score is not None]
    latencies = [r.execution.latency_ms for r in results if r.execution and r.execution.status == "success"]
    total_tokens = sum((r.execution.input_tokens + r.execution.output_tokens) for r in results if r.execution)
    total_cost = sum(r.execution.estimated_cost_usd for r in results if r.execution)

    run.completed_cases = completed
    run.failed_cases = failed
    run.avg_deterministic_score = round(sum(det_scores) / len(det_scores), 2) if det_scores else 0.0
    run.avg_judge_score = round(sum(judge_scores) / len(judge_scores), 2) if judge_scores else None
    run.avg_latency_ms = round(sum(latencies) / len(latencies), 2) if latencies else 0.0
    run.total_tokens = total_tokens
    run.estimated_cost_usd = round(total_cost, 8)


async def _evaluate_single_case(
    *,
    tc: DatasetTestCase,
    prompt_version: PromptVersion,
    provider: LLMProvider,
    model_name: str,
    use_llm_judge: bool,
    judge_provider: LLMProvider | None,
    judge_model_name: str | None,
) -> dict:
    """Execute LLM generation + scoring for one test case without holding a DB session."""
    rendered_user = render_user_prompt(prompt_version.user_template, tc.input_prompt, tc.reference_context)
    t0 = time.perf_counter()

    status = "success"
    response_text = ""
    input_tokens = 0
    output_tokens = 0
    latency_ms = 0.0
    error_type = None
    error_message = None
    attempts = 1

    try:
        resp = await provider.generate(
            model=model_name,
            system_prompt=prompt_version.system_prompt,
            user_prompt=rendered_user,
            temperature=prompt_version.temperature,
            max_tokens=prompt_version.max_tokens,
        )
        response_text = resp.text
        input_tokens = resp.input_tokens
        output_tokens = resp.output_tokens
        latency_ms = resp.latency_ms
        attempts = resp.attempts
    except ProviderError as err:
        status = "failed"
        error_type = err.error_type
        error_message = err.message
    except Exception as exc:
        status = "failed"
        error_type = "unexpected_error"
        error_message = str(exc)

    det = None
    j_status = "skipped"
    j_scores_dict = None
    j_overall = None
    j_expl = None
    j_issues: list[str] = []
    passed = False

    if status == "success":
        det = evaluate_deterministic(
            actual_output=response_text,
            expected_answer=tc.expected_answer,
            expected_json_keys=tc.expected_json_keys,
        )
        if use_llm_judge and judge_provider and judge_model_name:
            j_status, j_parsed, j_overall, j_err = await evaluate_with_llm_judge(
                judge_provider=judge_provider,
                judge_model=judge_model_name,
                input_prompt=tc.input_prompt,
                expected_answer=tc.expected_answer,
                reference_context=tc.reference_context,
                actual_output=response_text,
            )
            if j_parsed:
                j_scores_dict = {
                    "correctness": j_parsed.correctness,
                    "relevance": j_parsed.relevance,
                    "groundedness": j_parsed.groundedness,
                    "instruction_following": j_parsed.instruction_following,
                    "hallucination_risk": j_parsed.hallucination_risk,
                }
                j_expl = j_parsed.explanation
                j_issues = j_parsed.issues
            elif j_err:
                j_expl = j_err

        passed = det.deterministic_score >= 60.0 and (det.json_schema_valid is not False)

    wall_case_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    return {
        "test_case": tc,
        "rendered_user": rendered_user,
        "status": status,
        "response_text": response_text,
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
        "latency_ms": latency_ms,
        "attempts": attempts,
        "error_type": error_type,
        "error_message": error_message,
        "det": det,
        "j_status": j_status,
        "j_scores_dict": j_scores_dict,
        "j_overall": j_overall,
        "j_expl": j_expl,
        "j_issues": j_issues,
        "passed": passed,
        "wall_case_ms": wall_case_ms,
    }


async def process_evaluation_job(
    session_factory: Callable[[], Session],
    *,
    job_id: str,
    worker_id: str,
    lease_seconds: float = 30.0,
) -> EvaluationJob | None:
    """Execute remaining test cases for a claimed EvaluationJob with bounded concurrency."""
    wall_start = time.perf_counter()
    settings = get_settings()
    should_redact = settings.redact_sensitive_traces

    db = session_factory()
    try:
        job = db.query(EvaluationJob).filter(EvaluationJob.id == job_id).first()
        if not job or job.status == "cancelled":
            return job
        run = db.query(EvaluationRun).filter(EvaluationRun.id == job.run_id).first()
        if not run:
            job.status = "failed"
            job.last_error = "Associated evaluation run not found"
            job.finished_at = _utcnow()
            db.commit()
            return job

        pv = db.query(PromptVersion).filter(PromptVersion.id == run.prompt_version_id).first()
        ds = db.query(Dataset).options(joinedload(Dataset.test_cases)).filter(Dataset.id == run.dataset_id).first()
        if not pv or not ds:
            job.status = "failed"
            job.last_error = "Prompt version or dataset missing"
            job.finished_at = _utcnow()
            run.status = "failed"
            run.completed_at = _utcnow()
            db.commit()
            return job

        existing_case_ids = {
            row[0]
            for row in db.query(EvaluationResult.test_case_id)
            .filter(EvaluationResult.run_id == run.id)
            .all()
        }
        remaining_cases = [tc for tc in ds.test_cases if tc.id not in existing_case_ids]

        provider, provider_name, _ = resolve_provider(db, run.provider_id)
        judge_provider = None
        if run.use_llm_judge:
            judge_provider, _, _ = resolve_provider(db, run.judge_provider_id or run.provider_id)

        concurrency = max(1, job.concurrency)
        total_cases = len(ds.test_cases)
        resumed_from = len(existing_case_ids)
        run_id = run.id
        project_id = run.project_id
        model_name = run.model_name
        use_llm_judge = run.use_llm_judge
        judge_model_name = run.judge_model_name
        is_demo = run.is_demo
    finally:
        db.close()

    semaphore = asyncio.Semaphore(concurrency)
    db_lock = asyncio.Lock()
    case_wall_times: list[float] = []
    cancelled = False

    async def _run_case(tc: DatasetTestCase) -> None:
        nonlocal cancelled
        async with semaphore:
            # Check cancellation before invoking provider
            async with db_lock:
                chk_db = session_factory()
                try:
                    cur_job = chk_db.query(EvaluationJob).filter(EvaluationJob.id == job_id).first()
                    if not cur_job or cur_job.status == "cancelled":
                        cancelled = True
                        return
                finally:
                    chk_db.close()

            outcome = await _evaluate_single_case(
                tc=tc,
                prompt_version=pv,
                provider=provider,
                model_name=model_name,
                use_llm_judge=use_llm_judge,
                judge_provider=judge_provider,
                judge_model_name=judge_model_name,
            )
            case_wall_times.append(outcome["wall_case_ms"])

            async with db_lock:
                wdb = session_factory()
                try:
                    # Idempotency guard in case another worker already persisted this case
                    exists = (
                        wdb.query(EvaluationResult.id)
                        .filter(
                            EvaluationResult.run_id == run_id,
                            EvaluationResult.test_case_id == tc.id,
                        )
                        .first()
                    )
                    if exists:
                        return

                    cost = (
                        estimate_cost_usd(wdb, model_name, outcome["input_tokens"], outcome["output_tokens"])
                        if outcome["status"] == "success"
                        else 0.0
                    )
                    execution = ModelExecution(
                        project_id=project_id,
                        prompt_version_id=pv.id,
                        provider_name=provider_name,
                        model_name=model_name,
                        system_prompt=sanitize_text(pv.system_prompt, should_redact) or "",
                        user_prompt=sanitize_text(outcome["rendered_user"], should_redact) or "",
                        response_text=sanitize_text(outcome["response_text"], should_redact) or "",
                        temperature=pv.temperature,
                        max_tokens=pv.max_tokens,
                        input_tokens=outcome["input_tokens"],
                        output_tokens=outcome["output_tokens"],
                        latency_ms=outcome["latency_ms"],
                        estimated_cost_usd=cost,
                        status=outcome["status"],
                        error_type=outcome["error_type"],
                        error_message=sanitize_text(outcome["error_message"], should_redact),
                        is_demo=is_demo,
                    )
                    wdb.add(execution)
                    wdb.flush()

                    trace = ExecutionTrace(
                        execution_id=execution.id,
                        request_id=f"req_{uuid.uuid4().hex[:16]}",
                        spans=[
                            {
                                "name": "llm.generate",
                                "provider": provider_name,
                                "model": model_name,
                                "duration_ms": outcome["latency_ms"],
                                "attempts": outcome["attempts"],
                                "status": outcome["status"],
                            }
                        ],
                        metadata_json={
                            "temperature": pv.temperature,
                            "max_tokens": pv.max_tokens,
                            "eval_run_id": run_id,
                            "test_case_id": tc.id,
                            "worker_id": worker_id,
                            "job_id": job_id,
                        },
                        redacted=should_redact,
                    )
                    wdb.add(trace)

                    det = outcome["det"]
                    if outcome["status"] != "success" or det is None:
                        res = EvaluationResult(
                            run_id=run_id,
                            test_case_id=tc.id,
                            execution_id=execution.id,
                            actual_output="",
                            deterministic_score=0.0,
                            judge_status="skipped",
                            passed=False,
                            error_message=outcome["error_message"],
                        )
                    else:
                        res = EvaluationResult(
                            run_id=run_id,
                            test_case_id=tc.id,
                            execution_id=execution.id,
                            actual_output=outcome["response_text"],
                            exact_match=det.exact_match,
                            keyword_coverage=det.keyword_coverage,
                            json_schema_valid=det.json_schema_valid,
                            completeness_score=det.completeness_score,
                            deterministic_score=det.deterministic_score,
                            judge_status=outcome["j_status"],
                            judge_scores=outcome["j_scores_dict"],
                            judge_overall_score=outcome["j_overall"],
                            judge_explanation=outcome["j_expl"],
                            judge_issues=outcome["j_issues"],
                            passed=outcome["passed"],
                        )
                    wdb.add(res)

                    cur_run = wdb.query(EvaluationRun).filter(EvaluationRun.id == run_id).first()
                    if cur_run:
                        if outcome["status"] == "success":
                            cur_run.completed_cases += 1
                        else:
                            cur_run.failed_cases += 1

                    cur_job = wdb.query(EvaluationJob).filter(EvaluationJob.id == job_id).first()
                    if cur_job and cur_job.status == "running":
                        now = _utcnow()
                        cur_job.heartbeat_at = now
                        cur_job.lease_expires_at = now + timedelta(seconds=lease_seconds)

                    wdb.commit()
                finally:
                    wdb.close()

    await asyncio.gather(*(_run_case(tc) for tc in remaining_cases))

    wall_ms = round((time.perf_counter() - wall_start) * 1000.0, 2)
    executed_count = len(case_wall_times)
    throughput = round((executed_count / (wall_ms / 1000.0)), 2) if wall_ms > 0 else 0.0

    fdb = session_factory()
    try:
        job = fdb.query(EvaluationJob).filter(EvaluationJob.id == job_id).first()
        run = fdb.query(EvaluationRun).filter(EvaluationRun.id == run_id).first()
        if not job or not run:
            return job

        _recompute_run_aggregates(fdb, run)
        now = _utcnow()

        metrics = dict(job.metrics_json or {})
        metrics.update(
            {
                "wall_time_ms": wall_ms,
                "executed_cases": executed_count,
                "resumed_from_cases": resumed_from,
                "throughput_cases_per_sec": throughput,
                "p50_case_ms": _percentile(case_wall_times, 50),
                "p95_case_ms": _percentile(case_wall_times, 95),
                "concurrency": concurrency,
            }
        )
        job.metrics_json = metrics
        job.lease_expires_at = None
        job.finished_at = now

        if cancelled or job.status == "cancelled":
            job.status = "cancelled"
            run.status = "cancelled"
            run.completed_at = now
        else:
            job.status = "completed"
            run.status = "completed" if run.failed_cases < total_cases or total_cases == 0 else "failed"
            run.completed_at = now

        fdb.commit()
        fdb.refresh(job)
        return job
    finally:
        fdb.close()


class EvaluationWorkerPool:
    """Background asyncio worker loop that recovers stale jobs and processes queued runs."""

    def __init__(
        self,
        session_factory: Callable[[], Session],
        *,
        poll_interval_seconds: float = 0.25,
        lease_seconds: float = 30.0,
    ) -> None:
        self.session_factory = session_factory
        self.poll_interval_seconds = poll_interval_seconds
        self.lease_seconds = lease_seconds
        self.worker_id = f"worker-{uuid.uuid4().hex[:8]}"
        self._stop_event = asyncio.Event()
        self._task: asyncio.Task | None = None

    async def run_once(self) -> EvaluationJob | None:
        """Run one recovery + claim + process cycle (useful for tests and benchmarks)."""
        db = self.session_factory()
        try:
            recovered = recover_stale_jobs(db)
            if recovered:
                logger.warning("Recovered %d stale evaluation job(s): %s", len(recovered), recovered)
            job = claim_next_job(db, worker_id=self.worker_id, lease_seconds=self.lease_seconds)
        finally:
            db.close()

        if not job:
            return None
        return await process_evaluation_job(
            self.session_factory,
            job_id=job.id,
            worker_id=self.worker_id,
            lease_seconds=self.lease_seconds,
        )

    async def _loop(self) -> None:
        logger.info("TraceLens async evaluation worker %s started", self.worker_id)
        while not self._stop_event.is_set():
            try:
                processed = await self.run_once()
                if processed is not None:
                    continue
            except Exception:
                logger.exception("Error in TraceLens evaluation worker loop")
            try:
                await asyncio.wait_for(self._stop_event.wait(), timeout=self.poll_interval_seconds)
            except asyncio.TimeoutError:
                pass
        logger.info("TraceLens async evaluation worker %s stopped", self.worker_id)

    def start(self) -> None:
        if self._task is None or self._task.done():
            self._stop_event.clear()
            self._task = asyncio.create_task(self._loop(), name=f"tracelens-{self.worker_id}")

    async def stop(self) -> None:
        self._stop_event.set()
        if self._task is not None:
            try:
                await asyncio.wait_for(self._task, timeout=5.0)
            except asyncio.TimeoutError:
                self._task.cancel()
            self._task = None
