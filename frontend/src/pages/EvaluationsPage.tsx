import { useEffect, useState } from "react";
import { api } from "../api/client";
import type { Dataset, EvaluationRun, Prompt, ProviderConfig } from "../types";
import { Badge, Button, Card, EmptyState, ErrorBanner, PageHeader } from "../components/ui";

export function EvaluationsPage() {
  const [runs, setRuns] = useState<EvaluationRun[]>([]);
  const [prompts, setPrompts] = useState<Prompt[]>([]);
  const [datasets, setDatasets] = useState<Dataset[]>([]);
  const [providers, setProviders] = useState<ProviderConfig[]>([]);
  const [selectedRunId, setSelectedRunId] = useState("");

  const [runName, setRunName] = useState("Eval Run");
  const [promptVersionId, setPromptVersionId] = useState("");
  const [datasetId, setDatasetId] = useState("");
  const [providerId, setProviderId] = useState("");
  const [modelName, setModelName] = useState("gpt-4o-mini");
  const [useJudge, setUseJudge] = useState(true);
  const [running, setRunning] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadAll = async () => {
    try {
      const [r, p, d, prov] = await Promise.all([
        api.listEvaluations(),
        api.listPrompts(),
        api.listDatasets(),
        api.listProviders(),
      ]);
      setRuns(r);
      setPrompts(p);
      setDatasets(d);
      setProviders(prov);
      if (r[0] && !selectedRunId) setSelectedRunId(r[0].id);
      if (p[0]?.versions[0] && !promptVersionId) setPromptVersionId(p[0].versions[0].id);
      if (d[0] && !datasetId) setDatasetId(d[0].id);
      if (prov[0] && !providerId) {
        setProviderId(prov[0].id);
        setModelName(prov[0].default_model);
      }
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to load evaluation data");
    }
  };

  useEffect(() => {
    loadAll();
  }, []);

  useEffect(() => {
    const hasActive = runs.some((r) => r.status === "queued" || r.status === "running");
    if (!hasActive) return;
    const timer = setInterval(() => {
      api.listEvaluations().then(setRuns).catch(() => {});
    }, 1000);
    return () => clearInterval(timer);
  }, [runs]);

  async function handleRunEval(asyncMode = true) {
    if (!promptVersionId || !datasetId) return;
    setError(null);
    setRunning(true);
    try {
      if (asyncMode) {
        const job = await api.enqueueAsyncEvaluation({
          name: runName.trim() || "Eval Run",
          prompt_version_id: promptVersionId,
          dataset_id: datasetId,
          provider_id: providerId || null,
          model_name: modelName,
          use_llm_judge: useJudge,
          judge_model_name: useJudge ? modelName : null,
          concurrency: 4,
        });
        const updatedRuns = await api.listEvaluations();
        setRuns(updatedRuns);
        setSelectedRunId(job.run_id);
      } else {
        const created = await api.createEvaluation({
          name: runName.trim() || "Eval Run",
          prompt_version_id: promptVersionId,
          dataset_id: datasetId,
          provider_id: providerId || null,
          model_name: modelName,
          use_llm_judge: useJudge,
          judge_model_name: useJudge ? modelName : null,
        });
        setRuns((prev) => [created, ...prev]);
        setSelectedRunId(created.id);
      }
    } catch (e) {
      setError(e instanceof Error ? e.message : "Evaluation failed");
    } finally {
      setRunning(false);
    }
  }

  async function handleCancelJob(jobId: string) {
    try {
      await api.cancelEvaluationJob(jobId);
      setRuns(await api.listEvaluations());
    } catch (e) {
      setError(e instanceof Error ? e.message : "Cancel failed");
    }
  }

  async function handleRetryJob(jobId: string) {
    try {
      await api.retryEvaluationJob(jobId);
      setRuns(await api.listEvaluations());
    } catch (e) {
      setError(e instanceof Error ? e.message : "Retry failed");
    }
  }

  const selectedRun = runs.find((r) => r.id === selectedRunId);
  const allVersions = prompts.flatMap((p) =>
    p.versions.map((v) => ({ id: v.id, label: `${p.name} (v${v.version_number})` }))
  );

  return (
    <div>
      <PageHeader
        title="Evaluation Runs"
        subtitle="Automated pipeline combining deterministic metrics with optional LLM-as-a-judge scoring"
      />
      <ErrorBanner message={error} />

      <Card className="mb-6">
        <h2 className="mb-3 text-sm font-semibold">Launch New Evaluation</h2>
        <div className="grid grid-cols-1 gap-3 md:grid-cols-5">
          <input
            type="text"
            value={runName}
            onChange={(e) => setRunName(e.target.value)}
            placeholder="Run name"
            className="rounded-lg border border-[#252b3b] bg-[#0b0d12] px-3 py-1.5 text-sm"
          />
          <select
            value={promptVersionId}
            onChange={(e) => setPromptVersionId(e.target.value)}
            className="rounded-lg border border-[#252b3b] bg-[#0b0d12] px-3 py-1.5 text-sm"
          >
            {allVersions.map((v) => (
              <option key={v.id} value={v.id}>{v.label}</option>
            ))}
          </select>
          <select
            value={datasetId}
            onChange={(e) => setDatasetId(e.target.value)}
            className="rounded-lg border border-[#252b3b] bg-[#0b0d12] px-3 py-1.5 text-sm"
          >
            {datasets.map((d) => (
              <option key={d.id} value={d.id}>{d.name}</option>
            ))}
          </select>
          <select
            value={providerId}
            onChange={(e) => setProviderId(e.target.value)}
            className="rounded-lg border border-[#252b3b] bg-[#0b0d12] px-3 py-1.5 text-sm"
          >
            {providers.map((p) => (
              <option key={p.id} value={p.id}>{p.name}</option>
            ))}
          </select>
          <div className="flex items-center gap-2">
            <label className="flex items-center gap-1.5 text-xs text-slate-300">
              <input type="checkbox" checked={useJudge} onChange={(e) => setUseJudge(e.target.checked)} className="accent-indigo-500" />
              LLM Judge
            </label>
            <Button onClick={() => handleRunEval(true)} disabled={running || !promptVersionId || !datasetId} className="ml-auto">
              {running ? "Queueing..." : "Run Async"}
            </Button>
          </div>
        </div>
      </Card>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        <Card className="space-y-2">
          <h2 className="text-sm font-semibold">Run History</h2>
          {runs.length === 0 ? (
            <EmptyState title="No runs yet" description="Launch an evaluation above." />
          ) : (
            runs.map((r) => (
              <button
                key={r.id}
                onClick={() => setSelectedRunId(r.id)}
                className={`w-full rounded-lg border p-2.5 text-left transition ${
                  r.id === selectedRunId ? "border-indigo-500/60 bg-[#1a1f2e]" : "border-[#252b3b] bg-[#0b0d12]"
                }`}
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="text-sm font-medium">{r.name}</span>
                  <div className="flex items-center gap-1">
                    <Badge tone={r.status === "completed" ? "success" : r.status === "failed" || r.status === "cancelled" ? "danger" : "warning"}>
                      {r.status}
                    </Badge>
                    {r.is_demo && <Badge tone="demo">DEMO</Badge>}
                  </div>
                </div>
                <div className="mt-1 text-xs text-slate-400">
                  Det: {r.avg_deterministic_score}% · Judge: {r.avg_judge_score ?? "—"}% · {r.avg_latency_ms} ms
                </div>
              </button>
            ))
          )}
        </Card>

        <Card className="lg:col-span-2">
          {!selectedRun ? (
            <EmptyState title="Select a run" description="Choose an evaluation run to inspect per-case metrics." />
          ) : (
            <>
              <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
                <div>
                  <h2 className="text-base font-semibold">{selectedRun.name}</h2>
                  <p className="text-xs text-slate-400">
                    Model: {selectedRun.model_name} · Completed: {selectedRun.completed_cases}/{selectedRun.total_cases} · Est. Cost: ${selectedRun.estimated_cost_usd.toFixed(6)}
                  </p>
                  {selectedRun.job && (
                    <p className="mt-1 text-xs text-slate-500">
                      Job {selectedRun.job.status} (attempt {selectedRun.job.attempt}/{selectedRun.job.max_attempts}, concurrency {selectedRun.job.concurrency})
                      {selectedRun.job.metrics_json?.throughput_cases_per_sec
                        ? ` · ${selectedRun.job.metrics_json.throughput_cases_per_sec} cases/s (${selectedRun.job.metrics_json.wall_time_ms} ms)`
                        : ""}
                    </p>
                  )}
                </div>
                <div className="flex items-center gap-2">
                  {selectedRun.job && (selectedRun.job.status === "queued" || selectedRun.job.status === "running") && (
                    <Button onClick={() => handleCancelJob(selectedRun.job!.id)}>Cancel</Button>
                  )}
                  {selectedRun.job && (selectedRun.job.status === "failed" || selectedRun.job.status === "cancelled") && (
                    <Button onClick={() => handleRetryJob(selectedRun.job!.id)}>Retry</Button>
                  )}
                  <a
                    href={`/api/evaluations/${selectedRun.id}/export?format=csv`}
                    className="rounded-lg border border-[#2e364a] bg-[#1c2130] px-3 py-1.5 text-xs font-medium text-slate-200 hover:bg-[#252b3b]"
                  >
                    Export CSV Report
                  </a>
                </div>
              </div>

              <div className="space-y-3">
                {selectedRun.results.map((res, idx) => (
                  <div key={res.id} className="rounded-lg border border-[#252b3b] bg-[#0b0d12] p-3 text-xs">
                    <div className="mb-1.5 flex flex-wrap items-center justify-between gap-2">
                      <span className="font-semibold text-slate-200">Case #{idx + 1}</span>
                      <div className="flex flex-wrap items-center gap-2">
                        <Badge tone={res.passed ? "success" : "danger"}>{res.passed ? "PASS" : "FAIL"}</Badge>
                        <Badge tone="info">Deterministic: {res.deterministic_score}%</Badge>
                        {res.judge_overall_score !== null && (
                          <Badge tone="warning">LLM Judge (subjective): {res.judge_overall_score}%</Badge>
                        )}
                      </div>
                    </div>
                    <div className="text-slate-300">Output: {res.actual_output || res.error_message || "(empty)"}</div>
                    <div className="mt-1.5 text-slate-500">
                      Exact match: {res.exact_match ? "Yes" : "No"} · Keyword coverage: {res.keyword_coverage}% · Completeness: {res.completeness_score}%
                      {res.json_schema_valid !== null && ` · JSON Valid: ${res.json_schema_valid ? "Yes" : "No"}`}
                    </div>
                    {res.judge_explanation && (
                      <div className="mt-1.5 rounded bg-[#12151e] p-2 text-slate-400">
                        Judge notes: {res.judge_explanation}
                      </div>
                    )}
                  </div>
                ))}
              </div>
            </>
          )}
        </Card>
      </div>
    </div>
  );
}
