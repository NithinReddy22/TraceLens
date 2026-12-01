# Evaluation Methodology

TraceLens strictly separates **objective deterministic metrics** from **subjective LLM-as-a-judge scores**:

## 1. Deterministic Metrics (`evaluator.py`)
- **Exact Match:** Case-insensitive exact string match against `expected_answer`.
- **Keyword Coverage:** Content-word overlap ratio (excluding common stopwords) between expected and actual output.
- **JSON Schema Compliance:** When `expected_json_keys` are specified, verifies valid JSON object parsing and presence of all required keys.
- **Completeness Score:** Checks non-empty output and relative length sanity compared to expected answer.
- **Deterministic Score (0–100):** Weighted combination of coverage, JSON validity (when applicable), completeness, and exact match.

## 2. LLM-as-a-Judge (Subjective)
- Executed against a separately configurable evaluator model/provider.
- Prompts the judge to return strict JSON validated via `JudgeOutputSchema` (Pydantic): `correctness`, `relevance`, `groundedness`, `instruction_following`, `hallucination_risk` (0–5), `explanation`, and `issues`.
- **Graceful Degradation:** If the judge times out, hits a rate limit, or returns invalid JSON, `judge_status` is recorded as `failed` without crashing the evaluation run.
- **Honest Framing:** Judge scores are explicitly labelled as subjective estimates in the UI and exported reports.
