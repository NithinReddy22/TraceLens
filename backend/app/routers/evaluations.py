import csv
import io

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy.orm import Session, joinedload

from app.database import get_db
from app.models import Dataset, EvaluationRun, PromptVersion
from app.schemas import CompareRequest, EvaluationRunCreate, EvaluationRunOut
from app.services.runner import execute_evaluation_run, get_default_project, resolve_provider

router = APIRouter(prefix="/api/evaluations", tags=["Evaluations"])


@router.get("", response_model=list[EvaluationRunOut])
def list_evaluations(db: Session = Depends(get_db)):
    return (
        db.query(EvaluationRun)
        .options(joinedload(EvaluationRun.results))
        .order_by(EvaluationRun.created_at.desc())
        .all()
    )


@router.get("/{run_id}", response_model=EvaluationRunOut)
def get_evaluation(run_id: str, db: Session = Depends(get_db)):
    run = (
        db.query(EvaluationRun)
        .options(joinedload(EvaluationRun.results))
        .filter(EvaluationRun.id == run_id)
        .first()
    )
    if not run:
        raise HTTPException(status_code=404, detail="Evaluation run not found")
    return run


@router.post("", response_model=EvaluationRunOut, status_code=201)
async def create_and_run_evaluation(payload: EvaluationRunCreate, db: Session = Depends(get_db)):
    project = get_default_project(db)
    pv = db.query(PromptVersion).filter(PromptVersion.id == payload.prompt_version_id).first()
    if not pv:
        raise HTTPException(status_code=404, detail="Prompt version not found")
    ds = db.query(Dataset).options(joinedload(Dataset.test_cases)).filter(Dataset.id == payload.dataset_id).first()
    if not ds:
        raise HTTPException(status_code=404, detail="Dataset not found")
    if not ds.test_cases:
        raise HTTPException(status_code=400, detail="Dataset has no test cases to evaluate.")

    provider, provider_name, is_demo = resolve_provider(db, payload.provider_id)
    judge_provider = None
    judge_model = None
    if payload.use_llm_judge:
        judge_provider, _, _ = resolve_provider(db, payload.judge_provider_id or payload.provider_id)
        judge_model = payload.judge_model_name or payload.model_name

    run = await execute_evaluation_run(
        db,
        project_id=project.id,
        name=payload.name,
        prompt_version=pv,
        dataset=ds,
        provider=provider,
        provider_name=provider_name,
        model_name=payload.model_name,
        is_demo=is_demo,
        use_llm_judge=payload.use_llm_judge,
        judge_provider=judge_provider,
        judge_model_name=judge_model,
    )
    return get_evaluation(run.id, db)


@router.get("/{run_id}/export")
def export_evaluation_report(run_id: str, format: str = "csv", db: Session = Depends(get_db)):
    run = get_evaluation(run_id, db)
    if format == "json":
        return run

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow([
        "test_case_id", "passed", "deterministic_score", "exact_match",
        "keyword_coverage", "json_schema_valid", "judge_overall_score",
        "judge_explanation", "actual_output", "error_message",
    ])
    for r in run.results:
        writer.writerow([
            r.test_case_id,
            r.passed,
            r.deterministic_score,
            r.exact_match,
            r.keyword_coverage,
            r.json_schema_valid,
            r.judge_overall_score,
            r.judge_explanation or "",
            r.actual_output,
            r.error_message or "",
        ])
    return Response(
        content=buf.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="eval-report-{run.id[:8]}.csv"'},
    )


@router.post("/compare")
async def compare_configurations(payload: CompareRequest, db: Session = Depends(get_db)):
    project = get_default_project(db)
    ds = db.query(Dataset).options(joinedload(Dataset.test_cases)).filter(Dataset.id == payload.dataset_id).first()
    if not ds or not ds.test_cases:
        raise HTTPException(status_code=400, detail="Dataset not found or empty.")

    pv_a = db.query(PromptVersion).filter(PromptVersion.id == payload.config_a.prompt_version_id).first()
    pv_b = db.query(PromptVersion).filter(PromptVersion.id == payload.config_b.prompt_version_id).first()
    if not pv_a or not pv_b:
        raise HTTPException(status_code=404, detail="One or both prompt versions not found.")

    prov_a, prov_a_name, demo_a = resolve_provider(db, payload.config_a.provider_id)
    prov_b, prov_b_name, demo_b = resolve_provider(db, payload.config_b.provider_id)

    run_a = await execute_evaluation_run(
        db,
        project_id=project.id,
        name=f"Compare A: {payload.config_a.label}",
        prompt_version=pv_a,
        dataset=ds,
        provider=prov_a,
        provider_name=prov_a_name,
        model_name=payload.config_a.model_name,
        is_demo=demo_a,
        use_llm_judge=payload.use_llm_judge,
        judge_provider=prov_a if payload.use_llm_judge else None,
        judge_model_name=payload.config_a.model_name if payload.use_llm_judge else None,
        temperature_override=payload.config_a.temperature,
    )
    run_b = await execute_evaluation_run(
        db,
        project_id=project.id,
        name=f"Compare B: {payload.config_b.label}",
        prompt_version=pv_b,
        dataset=ds,
        provider=prov_b,
        provider_name=prov_b_name,
        model_name=payload.config_b.model_name,
        is_demo=demo_b,
        use_llm_judge=payload.use_llm_judge,
        judge_provider=prov_b if payload.use_llm_judge else None,
        judge_model_name=payload.config_b.model_name if payload.use_llm_judge else None,
        temperature_override=payload.config_b.temperature,
    )

    run_a_full = get_evaluation(run_a.id, db)
    run_b_full = get_evaluation(run_b.id, db)

    score_diff = round(run_a_full.avg_deterministic_score - run_b_full.avg_deterministic_score, 2)
    if abs(score_diff) >= 1.0:
        winner = payload.config_a.label if score_diff > 0 else payload.config_b.label
        reason = f"Higher deterministic score ({max(run_a_full.avg_deterministic_score, run_b_full.avg_deterministic_score)}% vs {min(run_a_full.avg_deterministic_score, run_b_full.avg_deterministic_score)}%)."
    else:
        winner = payload.config_a.label if run_a_full.avg_latency_ms <= run_b_full.avg_latency_ms else payload.config_b.label
        reason = f"Tied on quality; {winner} achieved lower average latency."

    return {
        "config_a": run_a_full,
        "config_b": run_b_full,
        "winner": winner,
        "summary": reason,
    }
