import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api/client";
import type { Trace } from "../types";
import { Badge, Button, Card, EmptyState, ErrorBanner, PageHeader } from "../components/ui";

export function TracesPage() {
  const [traces, setTraces] = useState<Trace[]>([]);
  const [q, setQ] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [modelFilter, setModelFilter] = useState("");
  const [minLatency, setMinLatency] = useState("");
  const [error, setError] = useState<string | null>(null);

  const load = () => {
    setError(null);
    api
      .listTraces({
        q,
        status: statusFilter,
        model: modelFilter,
        min_latency_ms: minLatency,
      })
      .then(setTraces)
      .catch((e) => setError(e.message));
  };

  useEffect(() => {
    load();
  }, []);

  return (
    <div>
      <PageHeader title="Trace Explorer" subtitle="Search and filter individual LLM executions, latency, token usage, and failures" />
      <ErrorBanner message={error} />

      <Card className="mb-4">
        <div className="grid grid-cols-1 gap-3 md:grid-cols-5">
          <input
            type="text"
            placeholder="Search request ID, prompt, output..."
            value={q}
            onChange={(e) => setQ(e.target.value)}
            className="rounded-lg border border-[#252b3b] bg-[#0b0d12] px-3 py-1.5 text-sm md:col-span-2"
          />
          <input
            type="text"
            placeholder="Model (e.g. gpt-4o-mini)"
            value={modelFilter}
            onChange={(e) => setModelFilter(e.target.value)}
            className="rounded-lg border border-[#252b3b] bg-[#0b0d12] px-3 py-1.5 text-sm"
          />
          <select
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
            className="rounded-lg border border-[#252b3b] bg-[#0b0d12] px-3 py-1.5 text-sm"
          >
            <option value="">All Statuses</option>
            <option value="success">Success</option>
            <option value="failed">Failed</option>
          </select>
          <div className="flex gap-2">
            <input
              type="number"
              placeholder="Min ms"
              value={minLatency}
              onChange={(e) => setMinLatency(e.target.value)}
              className="w-24 rounded-lg border border-[#252b3b] bg-[#0b0d12] px-2.5 py-1.5 text-sm"
            />
            <Button onClick={load} className="flex-1">Filter</Button>
          </div>
        </div>
      </Card>

      <Card>
        {traces.length === 0 ? (
          <EmptyState title="No traces found" description="Adjust filters or run a prompt in Playground." />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="border-b border-[#252b3b] text-xs uppercase text-slate-400">
                <tr>
                  <th className="py-2 pr-4">Request ID</th>
                  <th className="py-2 pr-4">Status</th>
                  <th className="py-2 pr-4">Model</th>
                  <th className="py-2 pr-4">Prompt Preview</th>
                  <th className="py-2 pr-4">Latency</th>
                  <th className="py-2 pr-4">Tokens</th>
                  <th className="py-2">Cost</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#1d2230]">
                {traces.map((t) => (
                  <tr key={t.id} className="hover:bg-[#171b26]">
                    <td className="py-2.5 pr-4 font-mono text-xs">
                      <Link to={`/traces/${t.id}`} className="text-indigo-400 hover:underline">
                        {t.request_id}
                      </Link>
                      {t.execution.is_demo && <span className="ml-2"><Badge tone="demo">DEMO</Badge></span>}
                    </td>
                    <td className="py-2.5 pr-4">
                      <Badge tone={t.execution.status === "success" ? "success" : "danger"}>
                        {t.execution.status}
                      </Badge>
                    </td>
                    <td className="py-2.5 pr-4 font-mono text-xs text-slate-300">{t.execution.model_name}</td>
                    <td className="max-w-xs truncate py-2.5 pr-4 text-xs text-slate-400">{t.execution.user_prompt}</td>
                    <td className="py-2.5 pr-4 text-xs">{t.execution.latency_ms} ms</td>
                    <td className="py-2.5 pr-4 text-xs text-slate-400">
                      {t.execution.input_tokens + t.execution.output_tokens}
                    </td>
                    <td className="py-2.5 font-mono text-xs">${t.execution.estimated_cost_usd.toFixed(6)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>
    </div>
  );
}
