import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { AppRoutes } from "../App";

function mockFetch(routes: Record<string, (url: string, init?: RequestInit) => unknown>) {
  globalThis.fetch = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input);
    for (const [prefix, handler] of Object.entries(routes)) {
      if (url.startsWith(prefix)) {
        const data = handler(url, init);
        return new Response(JSON.stringify(data), {
          status: 200,
          headers: { "Content-Type": "application/json" },
        });
      }
    }
    return new Response(JSON.stringify({ detail: "Not found" }), { status: 404 });
  }) as unknown as typeof fetch;
}

describe("TraceLens Frontend Core Flows", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it("executes a prompt in Playground and displays output + latency", async () => {
    mockFetch({
      "/api/settings/providers": () => [
        {
          id: "prov-1",
          name: "Demo Mock",
          provider_type: "mock",
          base_url: "mock://local",
          masked_api_key: "",
          has_api_key: false,
          default_model: "gpt-4o-mini",
          available_models: ["gpt-4o-mini"],
          is_active: true,
          created_at: "2026-12-01T00:00:00Z",
        },
      ],
      "/api/prompts": () => [],
      "/api/playground/run": () => ({
        execution_id: "ex-1",
        trace_id: "tr-1",
        request_id: "req_abc123",
        status: "success",
        provider_name: "Demo Mock",
        model_name: "gpt-4o-mini",
        response_text: "Use exponential backoff with jitter.",
        input_tokens: 20,
        output_tokens: 10,
        latency_ms: 42.5,
        estimated_cost_usd: 0.000009,
        error_type: null,
        error_message: null,
        is_demo: true,
      }),
    });

    render(
      <MemoryRouter initialEntries={["/playground"]}>
        <AppRoutes />
      </MemoryRouter>
    );

    fireEvent.click(screen.getByRole("button", { name: /Execute Prompt/i }));
    await waitFor(() => {
      expect(screen.getByText(/Use exponential backoff with jitter/i)).toBeInTheDocument();
      expect(screen.getByText(/42.5 ms/i)).toBeInTheDocument();
    });
  });

  it("creates a dataset on DatasetsPage", async () => {
    mockFetch({
      "/api/datasets": (_u, init) => {
        if (init?.method === "POST") {
          return {
            id: "ds-new",
            project_id: "p1",
            name: "Regression Suite",
            description: "",
            revision: 1,
            is_demo: false,
            created_at: "2026-12-01T00:00:00Z",
            updated_at: "2026-12-01T00:00:00Z",
            test_cases: [],
          };
        }
        return [];
      },
    });

    render(
      <MemoryRouter initialEntries={["/datasets"]}>
        <AppRoutes />
      </MemoryRouter>
    );

    fireEvent.change(screen.getByPlaceholderText("Dataset name"), { target: { value: "Regression Suite" } });
    fireEvent.click(screen.getByRole("button", { name: /Create Dataset/i }));

    await waitFor(() => {
      expect(screen.getAllByText("Regression Suite").length).toBeGreaterThan(0);
    });
  });

  it("initiates an evaluation run and shows results", async () => {
    mockFetch({
      "/api/evaluations": (_u, init) => {
        if (init?.method === "POST") {
          return {
            id: "run-new",
            project_id: "p1",
            name: "Eval Run",
            prompt_version_id: "pv-1",
            dataset_id: "ds-1",
            provider_id: "prov-1",
            model_name: "gpt-4o-mini",
            judge_model_name: "gpt-4o-mini",
            status: "completed",
            total_cases: 1,
            completed_cases: 1,
            failed_cases: 0,
            avg_deterministic_score: 95.0,
            avg_judge_score: 92.0,
            avg_latency_ms: 40.0,
            total_tokens: 30,
            estimated_cost_usd: 0.00001,
            is_demo: true,
            created_at: "2026-12-01T00:00:00Z",
            completed_at: "2026-12-01T00:00:01Z",
            results: [],
          };
        }
        return [];
      },
      "/api/prompts": () => [
        {
          id: "p1",
          project_id: "proj-1",
          name: "QA Prompt",
          description: "",
          is_demo: true,
          created_at: "2026-12-01T00:00:00Z",
          updated_at: "2026-12-01T00:00:00Z",
          versions: [
            {
              id: "pv-1",
              prompt_id: "p1",
              version_number: 1,
              system_prompt: "Answer clearly.",
              user_template: "{{input}}",
              model_name: "gpt-4o-mini",
              temperature: 0.2,
              max_tokens: 256,
              commit_message: "v1",
              created_at: "2026-12-01T00:00:00Z",
            },
          ],
        },
      ],
      "/api/datasets": () => [
        {
          id: "ds-1",
          project_id: "proj-1",
          name: "Core Suite",
          description: "",
          revision: 1,
          is_demo: true,
          created_at: "2026-12-01T00:00:00Z",
          updated_at: "2026-12-01T00:00:00Z",
          test_cases: [],
        },
      ],
      "/api/settings/providers": () => [
        {
          id: "prov-1",
          name: "Demo Mock",
          provider_type: "mock",
          base_url: "mock://local",
          masked_api_key: "",
          has_api_key: false,
          default_model: "gpt-4o-mini",
          available_models: ["gpt-4o-mini"],
          is_active: true,
          created_at: "2026-12-01T00:00:00Z",
        },
      ],
    });

    render(
      <MemoryRouter initialEntries={["/evaluations"]}>
        <AppRoutes />
      </MemoryRouter>
    );

    await waitFor(() => expect(screen.getByRole("button", { name: /Run Eval/i })).not.toBeDisabled());
    fireEvent.click(screen.getByRole("button", { name: /Run Eval/i }));

    await waitFor(() => {
      expect(screen.getByText(/Det: 95%/i)).toBeInTheDocument();
    });
  });

  it("renders Trace Inspection detail and error state cleanly", async () => {
    mockFetch({
      "/api/traces/tr-err": () => ({
        id: "tr-err",
        execution_id: "ex-err",
        request_id: "req_err_429",
        spans: [{ name: "llm.generate", status: "failed" }],
        metadata_json: {},
        redacted: false,
        created_at: "2026-12-01T00:00:00Z",
        execution: {
          id: "ex-err",
          provider_name: "OpenAI",
          model_name: "gpt-4o",
          prompt_version_id: null,
          system_prompt: "sys",
          user_prompt: "usr",
          response_text: "",
          temperature: 0.2,
          max_tokens: 256,
          input_tokens: 0,
          output_tokens: 0,
          latency_ms: 312.5,
          estimated_cost_usd: 0,
          status: "failed",
          error_type: "rate_limit_error",
          error_message: "HTTP 429 rate limit exceeded",
          is_demo: false,
          created_at: "2026-12-01T00:00:00Z",
        },
      }),
    });

    render(
      <MemoryRouter initialEntries={["/traces/tr-err"]}>
        <AppRoutes />
      </MemoryRouter>
    );

    await waitFor(() => {
      expect(screen.getByText(/req_err_429/i)).toBeInTheDocument();
      expect(screen.getByText(/HTTP 429 rate limit exceeded/i)).toBeInTheDocument();
    });
  });
});
