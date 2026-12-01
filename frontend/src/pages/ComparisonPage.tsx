import { useEffect, useState } from "react";
import { api } from "../api/client";
import type { Dataset, EvaluationRun, Prompt, ProviderConfig } from "../types";
import { Badge, Button, Card, ErrorBanner, PageHeader } from "../components/ui";

export function ComparisonPage() {
  const [datasets, setDatasets] = useState<Dataset[]>([]);
  const [prompts, setPrompts] = useState<Prompt[]>([]);
  const [providers, setProviders] = useState<ProviderConfig[]>([]);
  const [datasetId, setDatasetId] = useState("");

  const [verA, setVerA] = useState("");
  const [modelA, setModelA] = useState("gpt-4o-mini");
  const [tempA, setTempA] = useState(0.1);

  const [verB, setVerB] = useState("");
  const [modelB, setModelB] = useState("gpt-4o");
  const [tempB, setTempB] = useState(0.7);

  const [providerId, setProviderId] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<{
    config_a: EvaluationRun;
    config_b: EvaluationRun;
    winner: string;
    summary: string;
  } | null>(null);

  useEffect(() => {
    Promise.all([api.listDatasets(), api.listPrompts(), api.listProviders()])
      .then(([ds, pr, prov]) => {
        setDatasets(ds);
        setPrompts(pr);
        setProviders(prov);
        if (ds[0]) setDatasetId(ds[0].id);
        const versions = pr.flatMap((p) => p.versions);
        if (versions[0]) setVerA(versions[0].id);
        if (versions[1]) setVerB(versions[1].id);
        else if (versions[0]) setVerB(versions[0].id);
        if (prov[0]) setProviderId(prov[0].id);
      })
      .catch((e) => setError(e.message));
  }, []);

  const allVersions = prompts.flatMap((p) =>
    p.versions.map((v) => ({ id: v.id, label: `${p.name} v${v.version_number}` }))
  );

  async function handleCompare() {
    if (!datasetId || !verA || !verB) return;
    setError(null);
    setLoading(true);
    try {
      const res = await api.compareConfigs({
        dataset_id: datasetId,
        use_llm_judge: false,
        config_a: { label: `Config A (${modelA})`, prompt_version_id: verA, provider_id: providerId || null, model_name: modelA, temperature: tempA },
        config_b: { label: `Config B (${modelB})`, prompt_version_id: verB, provider_id: providerId || null, model_name: modelB, temperature: tempB },
      });
      setResult(res);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Comparison failed");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div>
      <PageHeader title="Experiment Comparison" subtitle="Compare two models, prompt versions, or temperatures side-by-side on the same dataset" />
      <ErrorBanner message={error} />

      <Card className="mb-6 space-y-4">
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
          <div>
            <label className="mb-1 block text-xs text-slate-400">Dataset</label>
            <select value={datasetId} onChange={(e) => setDatasetId(e.target.value)} className="w-full rounded-lg border border-[#252b3b] bg-[#0b0d12] px-3 py-2 text-sm">
              {datasets.map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}
            </select>
          </div>
          <div>
            <label className="mb-1 block text-xs text-slate-400">Provider</label>
            <select value={providerId} onChange={(e) => setProviderId(e.target.value)} className="w-full rounded-lg border border-[#252b3b] bg-[#0b0d12] px-3 py-2 text-sm">
              {providers.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
            </select>
          </div>
        </div>

        <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
          <div className="space-y-2 rounded-lg border border-[#252b3b] bg-[#0b0d12] p-3">
            <div className="text-xs font-semibold text-indigo-300">Configuration A</div>
            <select value={verA} onChange={(e) => setVerA(e.target.value)} className="w-full rounded border border-[#252b3b] bg-[#12151e] px-2.5 py-1.5 text-xs">
              {allVersions.map((v) => <option key={v.id} value={v.id}>{v.label}</option>)}
            </select>
            <div className="flex gap-2">
              <input type="text" value={modelA} onChange={(e) => setModelA(e.target.value)} className="flex-1 rounded border border-[#252b3b] bg-[#12151e] px-2.5 py-1.5 text-xs" />
              <input type="number" step="0.1" value={tempA} onChange={(e) => setTempA(parseFloat(e.target.value))} className="w-20 rounded border border-[#252b3b] bg-[#12151e] px-2 py-1.5 text-xs" />
            </div>
          </div>

          <div className="space-y-2 rounded-lg border border-[#252b3b] bg-[#0b0d12] p-3">
            <div className="text-xs font-semibold text-emerald-300">Configuration B</div>
            <select value={verB} onChange={(e) => setVerB(e.target.value)} className="w-full rounded border border-[#252b3b] bg-[#12151e] px-2.5 py-1.5 text-xs">
              {allVersions.map((v) => <option key={v.id} value={v.id}>{v.label}</option>)}
            </select>
            <div className="flex gap-2">
              <input type="text" value={modelB} onChange={(e) => setModelB(e.target.value)} className="flex-1 rounded border border-[#252b3b] bg-[#12151e] px-2.5 py-1.5 text-xs" />
              <input type="number" step="0.1" value={tempB} onChange={(e) => setTempB(parseFloat(e.target.value))} className="w-20 rounded border border-[#252b3b] bg-[#12151e] px-2 py-1.5 text-xs" />
            </div>
          </div>
        </div>

        <Button onClick={handleCompare} disabled={loading || !datasetId || !verA || !verB}>
          {loading ? "Running Comparison..." : "Run Side-by-Side Comparison"}
        </Button>
      </Card>

      {result && (
        <div className="space-y-4">
          <Card className="border-indigo-500/40 bg-indigo-500/10">
            <div className="flex items-center gap-2">
              <Badge tone="success">Winner: {result.winner}</Badge>
              <span className="text-sm text-slate-200">{result.summary}</span>
            </div>
          </Card>

          <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
            {[result.config_a, result.config_b].map((run, i) => (
              <Card key={run.id} className="space-y-2">
                <div className="flex items-center justify-between">
                  <h3 className="text-sm font-semibold">{i === 0 ? "Config A" : "Config B"}: {run.model_name}</h3>
                  <Badge tone="info">Score: {run.avg_deterministic_score}%</Badge>
                </div>
                <div className="grid grid-cols-3 gap-2 text-xs text-slate-400">
                  <div>Avg Latency: <strong className="text-slate-200">{run.avg_latency_ms} ms</strong></div>
                  <div>Tokens: <strong className="text-slate-200">{run.total_tokens}</strong></div>
                  <div>Est. Cost: <strong className="text-slate-200">${run.estimated_cost_usd.toFixed(6)}</strong></div>
                </div>
                <div className="text-xs text-slate-400">
                  Failure rate: {run.total_cases ? ((run.failed_cases / run.total_cases) * 100).toFixed(1) : 0}%
                </div>
              </Card>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
