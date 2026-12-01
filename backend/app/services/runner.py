import uuid
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import (
    Dataset,
    EvaluationResult,
    EvaluationRun,
    ExecutionTrace,
    ModelExecution,
    Project,
    PromptVersion,
    ProviderConfig,
)
from app.providers.base import LLMProvider, ProviderError
from app.providers.mock_provider import MockLLMProvider
from app.providers.openai_compat import OpenAICompatibleProvider
from app.security import decrypt_api_key, sanitize_text
from app.services.evaluator import evaluate_deterministic, evaluate_with_llm_judge
from app.services.pricing import estimate_cost_usd


def resolve_provider(db: Session, provider_id: str | None) -> tuple[LLMProvider, str, bool]:
    """Return (provider_instance, provider_name, is_demo)."""
    settings = get_settings()
    if provider_id:
        cfg = db.query(ProviderConfig).filter(ProviderConfig.id == provider_id).first()
        if cfg:
            if cfg.provider_type == "mock":
                return MockLLMProvider(name=cfg.name), cfg.name, True
            api_key = decrypt_api_key(cfg.encrypted_api_key)
            return (
                OpenAICompatibleProvider(
                    name=cfg.name,
                    base_url=cfg.base_url,
                    api_key=api_key,
                    timeout_seconds=settings.llm_timeout_seconds,
                    max_retries=settings.llm_max_retries,
                ),
                cfg.name,
                False,
            )

    if settings.openai_api_key:
        return (
            OpenAICompatibleProvider(
                name="env-openai",
                base_url=settings.openai_base_url,
                api_key=settings.openai_api_key,
                timeout_seconds=settings.llm_timeout_seconds,
                max_retries=settings.llm_max_retries,
            ),
            "env-openai",
            False,
        )

    return MockLLMProvider(name="demo-mock"), "demo-mock", True


def get_default_project(db: Session) -> Project:
    proj = db.query(Project).order_by(Project.created_at.asc()).first()
    if not proj:
        proj = Project(name="Default Workspace", description="Primary TraceLens workspace", is_demo=False)
        db.add(proj)
        db.commit()
        db.refresh(proj)
    return proj


async def execute_and_trace(
    db: Session,
    *,
    project_id: str,
    provider: LLMProvider,
    provider_name: str,
    model_name: str,
    system_prompt: str,
    user_prompt: str,
    temperature: float,
    max_tokens: int,
    prompt_version_id: str | None = None,
    is_demo: bool = False,
    redact_sensitive: bool = False,
    extra_metadata: dict | None = None,
) -> ModelExecution:
    request_id = f"req_{uuid.uuid4().hex[:16]}"
    settings = get_settings()
    should_redact = redact_sensitive or settings.redact_sensitive_traces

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
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            temperature=temperature,
            max_tokens=max_tokens,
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

    cost = estimate_cost_usd(db, model_name, input_tokens, output_tokens) if status == "success" else 0.0

    execution = ModelExecution(
        project_id=project_id,
        prompt_version_id=prompt_version_id,
        provider_name=provider_name,
        model_name=model_name,
        system_prompt=sanitize_text(system_prompt, should_redact) or "",
        user_prompt=sanitize_text(user_prompt, should_redact) or "",
        response_text=sanitize_text(response_text, should_redact) or "",
        temperature=temperature,
        max_tokens=max_tokens,
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        latency_ms=latency_ms,
        estimated_cost_usd=cost,
        status=status,
        error_type=error_type,
        error_message=sanitize_text(error_message, should_redact),
        is_demo=is_demo,
    )
    db.add(execution)
    db.flush()

    trace = ExecutionTrace(
        execution_id=execution.id,
        request_id=request_id,
        spans=[
            {
                "name": "llm.generate",
                "provider": provider_name,
                "model": model_name,
                "duration_ms": latency_ms,
                "attempts": attempts,
                "status": status,
            }
        ],
        metadata_json={
            "temperature": temperature,
            "max_tokens": max_tokens,
            **(extra_metadata or {}),
        },
        redacted=should_redact,
    )
    db.add(trace)
    db.commit()
    db.refresh(execution)
    return execution


def render_user_prompt(template: str, input_prompt: str, context: str | None) -> str:
    rendered = template.strip()
    if "{input}" in rendered or "{{input}}" in rendered:
        rendered = rendered.replace("{{input}}", input_prompt).replace("{input}", input_prompt)
    elif rendered:
        rendered = f"{rendered}\n\n{input_prompt}"
    else:
        rendered = input_prompt

    if context:
        if "{context}" in rendered or "{{context}}" in rendered:
            rendered = rendered.replace("{{context}}", context).replace("{context}", context)
        else:
            rendered = f"Context:\n{context}\n\n{rendered}"
    return rendered


async def execute_evaluation_run(
    db: Session,
    *,
    project_id: str,
    name: str,
    prompt_version: PromptVersion,
    dataset: Dataset,
    provider: LLMProvider,
    provider_name: str,
    model_name: str,
    is_demo: bool,
    use_llm_judge: bool = False,
    judge_provider: LLMProvider | None = None,
    judge_model_name: str | None = None,
    temperature_override: float | None = None,
) -> EvaluationRun:
    cases = dataset.test_cases
    run = EvaluationRun(
        project_id=project_id,
        name=name,
        prompt_version_id=prompt_version.id,
        dataset_id=dataset.id,
        model_name=model_name,
        judge_model_name=judge_model_name if use_llm_judge else None,
        status="running",
        total_cases=len(cases),
        is_demo=is_demo,
    )
    db.add(run)
    db.commit()
    db.refresh(run)

    det_scores: list[float] = []
    judge_scores: list[float] = []
    latencies: list[float] = []
    total_tokens = 0
    total_cost = 0.0
    failed = 0
    completed = 0

    temp = temperature_override if temperature_override is not None else prompt_version.temperature

    for tc in cases:
        rendered_user = render_user_prompt(prompt_version.user_template, tc.input_prompt, tc.reference_context)
        execution = await execute_and_trace(
            db,
            project_id=project_id,
            provider=provider,
            provider_name=provider_name,
            model_name=model_name,
            system_prompt=prompt_version.system_prompt,
            user_prompt=rendered_user,
            temperature=temp,
            max_tokens=prompt_version.max_tokens,
            prompt_version_id=prompt_version.id,
            is_demo=is_demo,
            extra_metadata={"eval_run_id": run.id, "test_case_id": tc.id},
        )

        if execution.status != "success":
            failed += 1
            res = EvaluationResult(
                run_id=run.id,
                test_case_id=tc.id,
                execution_id=execution.id,
                actual_output="",
                deterministic_score=0.0,
                judge_status="skipped",
                passed=False,
                error_message=execution.error_message,
            )
            db.add(res)
            continue

        completed += 1
        latencies.append(execution.latency_ms)
        total_tokens += execution.input_tokens + execution.output_tokens
        total_cost += execution.estimated_cost_usd

        det = evaluate_deterministic(
            actual_output=execution.response_text,
            expected_answer=tc.expected_answer,
            expected_json_keys=tc.expected_json_keys,
        )
        det_scores.append(det.deterministic_score)

        j_status = "skipped"
        j_scores_dict = None
        j_overall = None
        j_expl = None
        j_issues: list[str] = []

        if use_llm_judge and judge_provider and judge_model_name:
            j_status, j_parsed, j_overall, j_err = await evaluate_with_llm_judge(
                judge_provider=judge_provider,
                judge_model=judge_model_name,
                input_prompt=tc.input_prompt,
                expected_answer=tc.expected_answer,
                reference_context=tc.reference_context,
                actual_output=execution.response_text,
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
                if j_overall is not None:
                    judge_scores.append(j_overall)
            elif j_err:
                j_expl = j_err

        passed = det.deterministic_score >= 60.0 and (det.json_schema_valid is not False)
        res = EvaluationResult(
            run_id=run.id,
            test_case_id=tc.id,
            execution_id=execution.id,
            actual_output=execution.response_text,
            exact_match=det.exact_match,
            keyword_coverage=det.keyword_coverage,
            json_schema_valid=det.json_schema_valid,
            completeness_score=det.completeness_score,
            deterministic_score=det.deterministic_score,
            judge_status=j_status,
            judge_scores=j_scores_dict,
            judge_overall_score=j_overall,
            judge_explanation=j_expl,
            judge_issues=j_issues,
            passed=passed,
        )
        db.add(res)

    run.completed_cases = completed
    run.failed_cases = failed
    run.avg_deterministic_score = round(sum(det_scores) / len(det_scores), 2) if det_scores else 0.0
    run.avg_judge_score = round(sum(judge_scores) / len(judge_scores), 2) if judge_scores else None
    run.avg_latency_ms = round(sum(latencies) / len(latencies), 2) if latencies else 0.0
    run.total_tokens = total_tokens
    run.estimated_cost_usd = round(total_cost, 8)
    run.status = "completed" if failed < len(cases) or len(cases) == 0 else "failed"
    run.completed_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(run)
    return run
