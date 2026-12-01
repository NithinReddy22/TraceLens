import pytest
from pydantic import ValidationError

from app.providers.mock_provider import MockLLMProvider
from app.services.evaluator import evaluate_deterministic, evaluate_with_llm_judge, parse_judge_json


def test_deterministic_metrics_and_json_schema():
    res = evaluate_deterministic(
        actual_output='{"status": "resolved", "priority": "high"}',
        expected_answer='{"status": "resolved", "priority": "high"}',
        expected_json_keys=["status", "priority"],
    )
    assert res.exact_match is True
    assert res.json_schema_valid is True
    assert res.deterministic_score == 100.0

    bad_json = evaluate_deterministic(
        actual_output="not valid json",
        expected_answer='{"status": "resolved"}',
        expected_json_keys=["status"],
    )
    assert bad_json.json_schema_valid is False
    assert bad_json.deterministic_score < 60.0


def test_judge_json_validation_rejects_out_of_range():
    with pytest.raises(ValidationError):
        parse_judge_json('{"correctness": 99, "relevance": 4, "groundedness": 4, "instruction_following": 4, "hallucination_risk": 1, "explanation": "bad"}')


@pytest.mark.asyncio
async def test_llm_judge_graceful_degradation_on_failure():
    failing_judge = MockLLMProvider(simulate_error="timeout")
    status, parsed, overall, err = await evaluate_with_llm_judge(
        judge_provider=failing_judge,
        judge_model="gpt-4o",
        input_prompt="Hi",
        expected_answer="Hello",
        reference_context=None,
        actual_output="Hello",
    )
    assert status == "failed"
    assert parsed is None
    assert overall is None
    assert err is not None and "degraded" in err.lower()
