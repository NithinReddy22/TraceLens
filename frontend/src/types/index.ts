export interface PromptVersion {
  id: string;
  prompt_id: string;
  version_number: number;
  system_prompt: string;
  user_template: string;
  model_name: string;
  temperature: number;
  max_tokens: number;
  commit_message: string;
  created_at: string;
}

export interface Prompt {
  id: string;
  project_id: string;
  name: string;
  description: string;
  is_demo: boolean;
  created_at: string;
  updated_at: string;
  versions: PromptVersion[];
}

export interface TestCase {
  id: string;
  dataset_id: string;
  input_prompt: string;
  expected_answer: string;
  reference_context: string | null;
  tags: string[];
  expected_json_keys: string[];
  created_at: string;
}

export interface Dataset {
  id: string;
  project_id: string;
  name: string;
  description: string;
  revision: number;
  is_demo: boolean;
  created_at: string;
  updated_at: string;
  test_cases: TestCase[];
}

export interface PlaygroundRunResponse {
  execution_id: string;
  trace_id: string;
  request_id: string;
  status: string;
  provider_name: string;
  model_name: string;
  response_text: string;
  input_tokens: number;
  output_tokens: number;
  latency_ms: number;
  estimated_cost_usd: number;
  error_type: string | null;
  error_message: string | null;
  is_demo: boolean;
}

export interface EvaluationResult {
  id: string;
  run_id: string;
  test_case_id: string;
  execution_id: string | null;
  actual_output: string;
  exact_match: boolean;
  keyword_coverage: number;
  json_schema_valid: boolean | null;
  completeness_score: number;
  deterministic_score: number;
  judge_status: string;
  judge_scores: Record<string, number> | null;
  judge_overall_score: number | null;
  judge_explanation: string | null;
  judge_issues: string[];
  passed: boolean;
  error_message: string | null;
  created_at: string;
}

export interface EvaluationRun {
  id: string;
  project_id: string;
  name: string;
  prompt_version_id: string;
  dataset_id: string;
  provider_id: string | null;
  model_name: string;
  judge_model_name: string | null;
  status: string;
  total_cases: number;
  completed_cases: number;
  failed_cases: number;
  avg_deterministic_score: number;
  avg_judge_score: number | null;
  avg_latency_ms: number;
  total_tokens: number;
  estimated_cost_usd: number;
  is_demo: boolean;
  created_at: string;
  completed_at: string | null;
  results: EvaluationResult[];
  job?: EvaluationJob | null;
}

export interface EvaluationJob {
  id: string;
  run_id: string;
  status: string;
  worker_id: string | null;
  attempt: number;
  max_attempts: number;
  concurrency: number;
  heartbeat_at: string | null;
  lease_expires_at: string | null;
  started_at: string | null;
  finished_at: string | null;
  last_error: string | null;
  metrics_json: Record<string, number>;
  created_at: string;
  updated_at: string;
}

export interface TraceExecutionSummary {
  id: string;
  provider_name: string;
  model_name: string;
  prompt_version_id: string | null;
  system_prompt: string;
  user_prompt: string;
  response_text: string;
  temperature: number;
  max_tokens: number;
  input_tokens: number;
  output_tokens: number;
  latency_ms: number;
  estimated_cost_usd: number;
  status: string;
  error_type: string | null;
  error_message: string | null;
  is_demo: boolean;
  created_at: string;
}

export interface Trace {
  id: string;
  execution_id: string;
  request_id: string;
  spans: Array<Record<string, unknown>>;
  metadata_json: Record<string, unknown>;
  redacted: boolean;
  created_at: string;
  execution: TraceExecutionSummary;
}

export interface ProviderConfig {
  id: string;
  name: string;
  provider_type: "openai_compatible" | "mock";
  base_url: string;
  masked_api_key: string;
  has_api_key: boolean;
  default_model: string;
  available_models: string[];
  is_active: boolean;
  created_at: string;
}

export interface PricingConfig {
  id: string;
  model_name: string;
  provider_name: string;
  input_cost_per_1m: number;
  output_cost_per_1m: number;
  updated_at: string;
}

export interface AnalyticsOverview {
  total_calls: number;
  success_calls: number;
  failed_calls: number;
  success_rate: number;
  failure_rate: number;
  demo_calls: number;
  live_calls: number;
  total_estimated_spend_usd: number;
  avg_latency_ms: number;
  p50_latency_ms: number;
  p95_latency_ms: number;
  total_input_tokens: number;
  total_output_tokens: number;
  total_tokens: number;
  total_eval_runs: number;
  model_breakdown: Array<{
    model_name: string;
    calls: number;
    failed: number;
    input_tokens: number;
    output_tokens: number;
    estimated_cost_usd: number;
    avg_latency_ms: number;
  }>;
}
