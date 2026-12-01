import json
import re
from dataclasses import dataclass

from pydantic import ValidationError

from app.providers.base import LLMProvider, ProviderError
from app.schemas import JudgeOutputSchema

_STOPWORDS = {
    "the", "a", "an", "is", "are", "was", "were", "in", "on", "at", "to", "for",
    "of", "and", "or", "with", "by", "as", "it", "this", "that", "be", "from",
}


@dataclass
class DeterministicEvalResult:
    exact_match: bool
    keyword_coverage: float
    json_schema_valid: bool | None
    completeness_score: float
    deterministic_score: float


def _tokenize_content(text: str) -> set[str]:
    tokens = re.findall(r"[a-z0-9_]+", text.lower())
    return {t for t in tokens if len(t) > 1 and t not in _STOPWORDS}


def evaluate_deterministic(
    *,
    actual_output: str,
    expected_answer: str,
    expected_json_keys: list[str] | None = None,
) -> DeterministicEvalResult:
    actual_clean = (actual_output or "").strip()
    expected_clean = (expected_answer or "").strip()

    exact = bool(expected_clean) and actual_clean.lower() == expected_clean.lower()

    exp_tokens = _tokenize_content(expected_clean)
    act_tokens = _tokenize_content(actual_clean)
    if exp_tokens:
        coverage = len(exp_tokens & act_tokens) / len(exp_tokens)
    else:
        coverage = 1.0 if actual_clean else 0.0

    json_valid: bool | None = None
    if expected_json_keys:
        try:
            # Strip optional markdown json fences
            candidate = re.sub(r"^```(?:json)?\s*|\s*```$", "", actual_clean, flags=re.IGNORECASE | re.DOTALL).strip()
            parsed = json.loads(candidate)
            json_valid = isinstance(parsed, dict) and all(k in parsed for k in expected_json_keys)
        except Exception:
            json_valid = False

    if not actual_clean:
        completeness = 0.0
    elif expected_clean:
        ratio = len(actual_clean) / max(1, len(expected_clean))
        completeness = min(1.0, ratio) if ratio < 1.0 else (1.0 if ratio <= 4.0 else 0.85)
    else:
        completeness = 1.0 if len(actual_clean) >= 10 else 0.5

    # Weighted deterministic score (0 - 100)
    if json_valid is not None:
        raw = (0.40 * coverage) + (0.40 * (1.0 if json_valid else 0.0)) + (0.20 * completeness)
    else:
        raw = (0.65 * coverage) + (0.20 * completeness) + (0.15 * (1.0 if exact else coverage))

    return DeterministicEvalResult(
        exact_match=exact,
        keyword_coverage=round(coverage * 100, 2),
        json_schema_valid=json_valid,
        completeness_score=round(completeness * 100, 2),
        deterministic_score=round(raw * 100, 2),
    )


def parse_judge_json(raw_text: str) -> JudgeOutputSchema:
    cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", (raw_text or "").strip(), flags=re.IGNORECASE | re.DOTALL).strip()
    data = json.loads(cleaned)
    return JudgeOutputSchema.model_validate(data)


async def evaluate_with_llm_judge(
    *,
    judge_provider: LLMProvider,
    judge_model: str,
    input_prompt: str,
    expected_answer: str,
    reference_context: str | None,
    actual_output: str,
) -> tuple[str, JudgeOutputSchema | None, float | None, str | None]:
    """Run LLM-as-a-judge safely. Never raises on judge failure; degrades gracefully."""
    system_prompt = (
        "You are an impartial LLM evaluation judge. Return STRICT JSON only with keys: "
        "correctness (0-5), relevance (0-5), groundedness (0-5), instruction_following (0-5), "
        "hallucination_risk (0-5, where 0 is no risk and 5 is severe hallucination), "
        "explanation (string), issues (array of strings)."
    )
    user_prompt = (
        f"Input Prompt:\n{input_prompt}\n\n"
        f"Expected Answer:\n{expected_answer or '(Not provided)'}\n\n"
        f"Reference Context:\n{reference_context or '(Not provided)'}\n\n"
        f"Model Output:\n{actual_output}\n"
    )
    try:
        resp = await judge_provider.generate(
            model=judge_model,
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            temperature=0.0,
            max_tokens=400,
        )
        parsed = parse_judge_json(resp.text)
        # Convert 0-5 dimensions into 0-100 overall subjective score (invert hallucination_risk)
        avg_pos = (
            parsed.correctness
            + parsed.relevance
            + parsed.groundedness
            + parsed.instruction_following
            + (5.0 - parsed.hallucination_risk)
        ) / 5.0
        overall = round((avg_pos / 5.0) * 100, 2)
        return "completed", parsed, overall, None
    except (ProviderError, json.JSONDecodeError, ValidationError, Exception) as exc:
        return "failed", None, None, f"Judge degraded safely: {exc}"
