import type {
  AnalyticsOverview,
  Dataset,
  EvaluationRun,
  PlaygroundRunResponse,
  PricingConfig,
  Prompt,
  PromptVersion,
  ProviderConfig,
  Trace,
} from "../types";

async function request<T>(url: string, options?: RequestInit): Promise<T> {
  const res = await fetch(url, {
    headers: { "Content-Type": "application/json", ...(options?.headers || {}) },
    ...options,
  });
  if (!res.ok) {
    let detail = `HTTP ${res.status}`;
    try {
      const err = await res.json();
      detail = err.detail || err.error || detail;
    } catch {
      // ignore non-json error body
    }
    throw new Error(detail);
  }
  if (res.status === 204) return undefined as T;
  return res.json();
}

export const api = {
  getAnalytics: (includeDemo = true) =>
    request<AnalyticsOverview>(`/api/analytics/overview?include_demo=${includeDemo}`),

  listPrompts: () => request<Prompt[]>("/api/prompts"),
  createPrompt: (body: {
    name: string;
    description: string;
    initial_version: {
      system_prompt: string;
      user_template: string;
      model_name: string;
      temperature: number;
      max_tokens: number;
      commit_message: string;
    };
  }) => request<Prompt>("/api/prompts", { method: "POST", body: JSON.stringify(body) }),
  createPromptVersion: (
    promptId: string,
    body: {
      system_prompt: string;
      user_template: string;
      model_name: string;
      temperature: number;
      max_tokens: number;
      commit_message: string;
    }
  ) => request<PromptVersion>(`/api/prompts/${promptId}/versions`, { method: "POST", body: JSON.stringify(body) }),
  restorePromptVersion: (promptId: string, versionId: string) =>
    request<PromptVersion>(`/api/prompts/${promptId}/restore/${versionId}`, { method: "POST" }),
  deletePrompt: (promptId: string) => request<void>(`/api/prompts/${promptId}`, { method: "DELETE" }),

  listDatasets: () => request<Dataset[]>("/api/datasets"),
  createDataset: (body: {
    name: string;
    description: string;
    test_cases: Array<{
      input_prompt: string;
      expected_answer: string;
      reference_context?: string;
      tags?: string[];
      expected_json_keys?: string[];
    }>;
  }) => request<Dataset>("/api/datasets", { method: "POST", body: JSON.stringify(body) }),
  addTestCase: (
    datasetId: string,
    body: {
      input_prompt: string;
      expected_answer: string;
      reference_context?: string;
      tags?: string[];
      expected_json_keys?: string[];
    }
  ) => request(`/api/datasets/${datasetId}/cases`, { method: "POST", body: JSON.stringify(body) }),
  importDatasetCsv: async (datasetId: string, file: File) => {
    const form = new FormData();
    form.append("file", file);
    const res = await fetch(`/api/datasets/${datasetId}/import-csv`, { method: "POST", body: form });
    if (!res.ok) {
      const err = await res.json().catch(() => ({}));
      throw new Error(err.detail || `CSV import failed (${res.status})`);
    }
    return res.json() as Promise<Dataset>;
  },

  runPlayground: (body: {
    provider_id?: string | null;
    model_name: string;
    system_prompt: string;
    user_prompt: string;
    temperature: number;
    max_tokens: number;
    prompt_version_id?: string | null;
    redact_sensitive?: boolean;
  }) => request<PlaygroundRunResponse>("/api/playground/run", { method: "POST", body: JSON.stringify(body) }),

  listEvaluations: () => request<EvaluationRun[]>("/api/evaluations"),
  createEvaluation: (body: {
    name: string;
    prompt_version_id: string;
    dataset_id: string;
    provider_id?: string | null;
    model_name: string;
    use_llm_judge: boolean;
    judge_model_name?: string | null;
  }) => request<EvaluationRun>("/api/evaluations", { method: "POST", body: JSON.stringify(body) }),
  enqueueAsyncEvaluation: (body: {
    name: string;
    prompt_version_id: string;
    dataset_id: string;
    provider_id?: string | null;
    model_name: string;
    use_llm_judge: boolean;
    judge_model_name?: string | null;
    concurrency?: number;
  }) => request<import("../types").EvaluationJob>("/api/evaluations/async", { method: "POST", body: JSON.stringify(body) }),
  cancelEvaluationJob: (jobId: string) =>
    request<import("../types").EvaluationJob>(`/api/evaluations/jobs/${jobId}/cancel`, { method: "POST" }),
  retryEvaluationJob: (jobId: string) =>
    request<import("../types").EvaluationJob>(`/api/evaluations/jobs/${jobId}/retry`, { method: "POST" }),

  compareConfigs: (body: {
    dataset_id: string;
    use_llm_judge: boolean;
    config_a: { label: string; prompt_version_id: string; provider_id?: string | null; model_name: string; temperature?: number };
    config_b: { label: string; prompt_version_id: string; provider_id?: string | null; model_name: string; temperature?: number };
  }) =>
    request<{ config_a: EvaluationRun; config_b: EvaluationRun; winner: string; summary: string }>(
      "/api/evaluations/compare",
      { method: "POST", body: JSON.stringify(body) }
    ),

  listTraces: (params?: Record<string, string>) => {
    const qs = params ? new URLSearchParams(Object.entries(params).filter(([, v]) => v !== "")).toString() : "";
    return request<Trace[]>(`/api/traces${qs ? `?${qs}` : ""}`);
  },
  getTrace: (traceId: string) => request<Trace>(`/api/traces/${traceId}`),

  listProviders: () => request<ProviderConfig[]>("/api/settings/providers"),
  saveProvider: (body: {
    name: string;
    provider_type: "openai_compatible" | "mock";
    base_url: string;
    api_key: string;
    default_model: string;
    available_models: string[];
    is_active: boolean;
  }) => request<ProviderConfig>("/api/settings/providers", { method: "POST", body: JSON.stringify(body) }),
  deleteProvider: (id: string) => request<void>(`/api/settings/providers/${id}`, { method: "DELETE" }),

  listPricing: () => request<PricingConfig[]>("/api/settings/pricing"),
  upsertPricing: (body: {
    model_name: string;
    provider_name: string;
    input_cost_per_1m: number;
    output_cost_per_1m: number;
  }) => request<PricingConfig>("/api/settings/pricing", { method: "POST", body: JSON.stringify(body) }),
};
