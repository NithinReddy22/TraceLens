import uuid
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.models import (
    Dataset,
    DatasetTestCase,
    EvaluationResult,
    EvaluationRun,
    ExecutionTrace,
    ModelExecution,
    ModelPricingConfig,
    Project,
    Prompt,
    PromptVersion,
    ProviderConfig,
)
from app.services.evaluator import evaluate_deterministic


def seed_demo_data(db: Session) -> None:
    """Seed realistic demo mode data if the database is empty."""
    if db.query(Project).first():
        return

    project = Project(
        name="TraceLens Demo Workspace",
        description="Pre-loaded demonstration workspace (simulated executions & metrics).",
        is_demo=True,
    )
    db.add(project)
    db.flush()

    # Providers
    mock_provider = ProviderConfig(
        name="Demo Mock Provider",
        provider_type="mock",
        base_url="mock://local",
        encrypted_api_key="",
        default_model="gpt-4o-mini",
        available_models=["gpt-4o-mini", "gpt-4o", "llama-3.1-70b"],
        is_active=True,
    )
    db.add(mock_provider)

    # Pricing configs
    pricing_rows = [
        ("gpt-4o-mini", "openai_compatible", 0.15, 0.60),
        ("gpt-4o", "openai_compatible", 2.50, 10.00),
        ("gpt-4.1-mini", "openai_compatible", 0.40, 1.60),
        ("claude-3-5-sonnet", "openai_compatible", 3.00, 15.00),
        ("llama-3.1-70b", "openai_compatible", 0.59, 0.79),
    ]
    for model_name, prov_name, in_cost, out_cost in pricing_rows:
        db.add(ModelPricingConfig(
            model_name=model_name,
            provider_name=prov_name,
            input_cost_per_1m=in_cost,
            output_cost_per_1m=out_cost,
        ))

    # Prompt 1 + 2 versions
    p1 = Prompt(
        project_id=project.id,
        name="Customer Support Grounded QA",
        description="Answers billing and SLA questions strictly from policy context.",
        is_demo=True,
    )
    db.add(p1)
    db.flush()

    pv1 = PromptVersion(
        prompt_id=p1.id,
        version_number=1,
        system_prompt="You are a helpful support assistant. Answer customer questions clearly.",
        user_template="Question: {{input}}",
        model_name="gpt-4o-mini",
        temperature=0.3,
        max_tokens=256,
        commit_message="Initial baseline prompt",
    )
    pv2 = PromptVersion(
        prompt_id=p1.id,
        version_number=2,
        system_prompt=(
            "You are a concise, policy-grounded support engineer. "
            "Use ONLY the provided context. If the answer is missing, say you do not know."
        ),
        user_template="Question: {{input}}",
        model_name="gpt-4o-mini",
        temperature=0.1,
        max_tokens=256,
        commit_message="Add strict grounding instruction & lower temperature",
    )
    db.add_all([pv1, pv2])

    # Prompt 2 (JSON Extraction)
    p2 = Prompt(
        project_id=project.id,
        name="Ticket JSON Triage Extractor",
        description="Extracts structured status, priority, and summary JSON.",
        is_demo=True,
    )
    db.add(p2)
    db.flush()
    pv_json = PromptVersion(
        prompt_id=p2.id,
        version_number=1,
        system_prompt="Extract ticket metadata as strict JSON with keys: status, priority, summary.",
        user_template="{{input}}",
        model_name="gpt-4o-mini",
        temperature=0.0,
        max_tokens=200,
        commit_message="Initial JSON schema prompt",
    )
    db.add(pv_json)

    # Dataset
    ds = Dataset(
        project_id=project.id,
        name="Support & Reliability Eval Suite v1",
        description="Core test cases covering refunds, rate limits, and JSON extraction.",
        revision=1,
        is_demo=True,
    )
    db.add(ds)
    db.flush()

    cases_data = [
        (
            "How many business days does a refund take?",
            "Refunds are processed within 5-7 business days to the original payment method.",
            "Policy: Standard refunds take 5-7 business days to return to the original payment method.",
            ["billing", "refund"],
            [],
        ),
        (
            "How should our client handle HTTP 429 rate limits?",
            "Use exponential backoff with jitter when handling HTTP 429 rate limits.",
            "API Guide: Retry 429 responses using exponential backoff with jitter.",
            ["reliability", "http"],
            [],
        ),
        (
            "Extract JSON for: Urgent refund processed within SLA for enterprise customer.",
            '{"status": "resolved", "priority": "high", "summary": "Refund processed within SLA."}',
            None,
            ["json", "extraction"],
            ["status", "priority", "summary"],
        ),
    ]
    tc_objs: list[DatasetTestCase] = []
    for inp, exp, ctx, tags, json_keys in cases_data:
        tc = DatasetTestCase(
            dataset_id=ds.id,
            input_prompt=inp,
            expected_answer=exp,
            reference_context=ctx,
            tags=tags,
            expected_json_keys=json_keys,
        )
        db.add(tc)
        tc_objs.append(tc)
    db.flush()

    # Sample Demo Evaluation Run + Traces
    run = EvaluationRun(
        project_id=project.id,
        name="Baseline v2 vs Support Eval Suite (Demo)",
        prompt_version_id=pv2.id,
        dataset_id=ds.id,
        model_name="gpt-4o-mini",
        judge_model_name="gpt-4o",
        status="completed",
        total_cases=3,
        completed_cases=3,
        failed_cases=0,
        avg_deterministic_score=89.5,
        avg_judge_score=91.2,
        avg_latency_ms=48.3,
        total_tokens=210,
        estimated_cost_usd=0.000095,
        is_demo=True,
        completed_at=datetime.now(timezone.utc),
    )
    db.add(run)
    db.flush()

    sample_outputs = [
        "Refunds are processed within 5-7 business days to the original payment method.",
        "Use exponential backoff with jitter when handling HTTP 429 rate limits.",
        '{"status": "resolved", "priority": "high", "summary": "Refund processed within SLA."}',
    ]
    for idx, (tc, out) in enumerate(zip(tc_objs, sample_outputs)):
        ex = ModelExecution(
            project_id=project.id,
            prompt_version_id=pv2.id,
            provider_name="Demo Mock Provider",
            model_name="gpt-4o-mini",
            system_prompt=pv2.system_prompt,
            user_prompt=tc.input_prompt,
            response_text=out,
            temperature=0.1,
            max_tokens=256,
            input_tokens=42 + idx * 5,
            output_tokens=24 + idx * 3,
            latency_ms=41.0 + idx * 7.2,
            estimated_cost_usd=0.000031,
            status="success",
            is_demo=True,
        )
        db.add(ex)
        db.flush()
        db.add(ExecutionTrace(
            execution_id=ex.id,
            request_id=f"req_demo_{uuid.uuid4().hex[:10]}",
            spans=[{"name": "llm.generate", "provider": "Demo Mock Provider", "model": "gpt-4o-mini", "duration_ms": ex.latency_ms, "attempts": 1, "status": "success"}],
            metadata_json={"eval_run_id": run.id, "demo": True},
            redacted=False,
        ))
        det = evaluate_deterministic(actual_output=out, expected_answer=tc.expected_answer, expected_json_keys=tc.expected_json_keys)
        db.add(EvaluationResult(
            run_id=run.id,
            test_case_id=tc.id,
            execution_id=ex.id,
            actual_output=out,
            exact_match=det.exact_match,
            keyword_coverage=det.keyword_coverage,
            json_schema_valid=det.json_schema_valid,
            completeness_score=det.completeness_score,
            deterministic_score=det.deterministic_score,
            judge_status="completed",
            judge_scores={"correctness": 4.6, "relevance": 4.7, "groundedness": 4.6, "instruction_following": 4.8, "hallucination_risk": 0.4},
            judge_overall_score=92.6,
            judge_explanation="Demo judge: Accurate, grounded response with no unsupported claims.",
            judge_issues=[],
            passed=True,
        ))

    # One simulated failure trace so observability error filtering is immediately visible
    failed_ex = ModelExecution(
        project_id=project.id,
        prompt_version_id=pv1.id,
        provider_name="Demo Mock Provider",
        model_name="gpt-4o",
        system_prompt=pv1.system_prompt,
        user_prompt="Simulate provider rate limit error trace",
        response_text="",
        temperature=0.3,
        max_tokens=256,
        input_tokens=0,
        output_tokens=0,
        latency_ms=312.5,
        estimated_cost_usd=0.0,
        status="failed",
        error_type="rate_limit_error",
        error_message="Simulated HTTP 429 rate limit exceeded after 2 retries.",
        is_demo=True,
    )
    db.add(failed_ex)
    db.flush()
    db.add(ExecutionTrace(
        execution_id=failed_ex.id,
        request_id=f"req_demo_err_{uuid.uuid4().hex[:8]}",
        spans=[{"name": "llm.generate", "provider": "Demo Mock Provider", "model": "gpt-4o", "duration_ms": 312.5, "attempts": 3, "status": "failed"}],
        metadata_json={"demo": True, "simulated_failure": True},
        redacted=False,
    ))

    db.commit()
