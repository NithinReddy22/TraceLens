from datetime import datetime
from typing import Any, Literal
from pydantic import BaseModel, Field


# --- Projects ---
class ProjectOut(BaseModel):
    id: str
    name: str
    description: str
    is_demo: bool
    created_at: datetime
    model_config = {"from_attributes": True}


# --- Prompts & Versions ---
class PromptVersionCreate(BaseModel):
    system_prompt: str = ""
    user_template: str = ""
    model_name: str = "gpt-4o-mini"
    temperature: float = Field(default=0.2, ge=0.0, le=2.0)
    max_tokens: int = Field(default=512, ge=1, le=32768)
    commit_message: str = ""


class PromptCreate(BaseModel):
    name: str = Field(min_length=1, max_length=140)
    description: str = ""
    initial_version: PromptVersionCreate


class PromptVersionOut(BaseModel):
    id: str
    prompt_id: str
    version_number: int
    system_prompt: str
    user_template: str
    model_name: str
    temperature: float
    max_tokens: int
    commit_message: str
    created_at: datetime
    model_config = {"from_attributes": True}


class PromptOut(BaseModel):
    id: str
    project_id: str
    name: str
    description: str
    is_demo: bool
    created_at: datetime
    updated_at: datetime
    versions: list[PromptVersionOut] = []
    model_config = {"from_attributes": True}


# --- Datasets & Test Cases ---
class TestCaseCreate(BaseModel):
    input_prompt: str = Field(min_length=1)
    expected_answer: str = ""
    reference_context: str | None = None
    tags: list[str] = []
    expected_json_keys: list[str] = []


class TestCaseOut(BaseModel):
    id: str
    dataset_id: str
    input_prompt: str
    expected_answer: str
    reference_context: str | None
    tags: list[str]
    expected_json_keys: list[str]
    created_at: datetime
    model_config = {"from_attributes": True}


class DatasetCreate(BaseModel):
    name: str = Field(min_length=1, max_length=140)
    description: str = ""
    test_cases: list[TestCaseCreate] = []


class DatasetOut(BaseModel):
    id: str
    project_id: str
    name: str
    description: str
    revision: int
    is_demo: bool
    created_at: datetime
    updated_at: datetime
    test_cases: list[TestCaseOut] = []
    model_config = {"from_attributes": True}


# --- Playground ---
class PlaygroundRunRequest(BaseModel):
    provider_id: str | None = None
    model_name: str = "gpt-4o-mini"
    system_prompt: str = ""
    user_prompt: str = Field(min_length=1)
    temperature: float = Field(default=0.2, ge=0.0, le=2.0)
    max_tokens: int = Field(default=512, ge=1, le=32768)
    prompt_version_id: str | None = None
    stream: bool = False
    redact_sensitive: bool = False


class PlaygroundRunResponse(BaseModel):
    execution_id: str
    trace_id: str
    request_id: str
    status: str
    provider_name: str
    model_name: str
    response_text: str
    input_tokens: int
    output_tokens: int
    latency_ms: float
    estimated_cost_usd: float
    error_type: str | None = None
    error_message: str | None = None
    is_demo: bool = False


# --- Evaluation & Judge ---
class JudgeOutputSchema(BaseModel):
    correctness: float = Field(ge=0.0, le=5.0)
    relevance: float = Field(ge=0.0, le=5.0)
    groundedness: float = Field(ge=0.0, le=5.0)
    instruction_following: float = Field(ge=0.0, le=5.0)
    hallucination_risk: float = Field(ge=0.0, le=5.0, description="0=no risk, 5=severe hallucination")
    explanation: str
    issues: list[str] = []


class EvaluationRunCreate(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    prompt_version_id: str
    dataset_id: str
    provider_id: str | None = None
    model_name: str = "gpt-4o-mini"
    use_llm_judge: bool = True
    judge_provider_id: str | None = None
    judge_model_name: str | None = None
    concurrency: int = Field(default=4, ge=1, le=32)


class EvaluationJobOut(BaseModel):
    id: str
    run_id: str
    status: str
    worker_id: str | None
    attempt: int
    max_attempts: int
    concurrency: int
    heartbeat_at: datetime | None
    lease_expires_at: datetime | None
    started_at: datetime | None
    finished_at: datetime | None
    last_error: str | None
    metrics_json: dict[str, Any]
    created_at: datetime
    updated_at: datetime
    model_config = {"from_attributes": True}


class EvaluationResultOut(BaseModel):
    id: str
    run_id: str
    test_case_id: str
    execution_id: str | None
    actual_output: str
    exact_match: bool
    keyword_coverage: float
    json_schema_valid: bool | None
    completeness_score: float
    deterministic_score: float
    judge_status: str
    judge_scores: dict[str, Any] | None
    judge_overall_score: float | None
    judge_explanation: str | None
    judge_issues: list[str]
    passed: bool
    error_message: str | None
    created_at: datetime
    model_config = {"from_attributes": True}


class EvaluationRunOut(BaseModel):
    id: str
    project_id: str
    name: str
    prompt_version_id: str
    dataset_id: str
    provider_id: str | None
    model_name: str
    judge_model_name: str | None
    status: str
    total_cases: int
    completed_cases: int
    failed_cases: int
    avg_deterministic_score: float
    avg_judge_score: float | None
    avg_latency_ms: float
    total_tokens: int
    estimated_cost_usd: float
    is_demo: bool
    created_at: datetime
    completed_at: datetime | None
    results: list[EvaluationResultOut] = []
    job: EvaluationJobOut | None = None
    model_config = {"from_attributes": True}


# --- Comparison ---
class CompareConfig(BaseModel):
    label: str
    prompt_version_id: str
    provider_id: str | None = None
    model_name: str
    temperature: float | None = None


class CompareRequest(BaseModel):
    dataset_id: str
    config_a: CompareConfig
    config_b: CompareConfig
    use_llm_judge: bool = False


# --- Traces ---
class TraceExecutionSummary(BaseModel):
    id: str
    provider_name: str
    model_name: str
    prompt_version_id: str | None
    system_prompt: str
    user_prompt: str
    response_text: str
    temperature: float
    max_tokens: int
    input_tokens: int
    output_tokens: int
    latency_ms: float
    estimated_cost_usd: float
    status: str
    error_type: str | None
    error_message: str | None
    is_demo: bool
    created_at: datetime
    model_config = {"from_attributes": True}


class TraceOut(BaseModel):
    id: str
    execution_id: str
    request_id: str
    spans: list[dict[str, Any]]
    metadata_json: dict[str, Any]
    redacted: bool
    created_at: datetime
    execution: TraceExecutionSummary
    model_config = {"from_attributes": True}


# --- Settings: Providers & Pricing ---
class ProviderCreate(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    provider_type: Literal["openai_compatible", "mock"] = "openai_compatible"
    base_url: str = "https://api.openai.com/v1"
    api_key: str = ""
    default_model: str = "gpt-4o-mini"
    available_models: list[str] = ["gpt-4o-mini", "gpt-4o"]
    is_active: bool = True


class ProviderOut(BaseModel):
    id: str
    name: str
    provider_type: str
    base_url: str
    masked_api_key: str
    has_api_key: bool
    default_model: str
    available_models: list[str]
    is_active: bool
    created_at: datetime


class PricingUpsert(BaseModel):
    model_name: str = Field(min_length=1, max_length=100)
    provider_name: str = "openai_compatible"
    input_cost_per_1m: float = Field(ge=0.0)
    output_cost_per_1m: float = Field(ge=0.0)


class PricingOut(BaseModel):
    id: str
    model_name: str
    provider_name: str
    input_cost_per_1m: float
    output_cost_per_1m: float
    updated_at: datetime
    model_config = {"from_attributes": True}
