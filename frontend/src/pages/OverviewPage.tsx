import { useEffect, useState } from "react";
import { api } from "../api/client";
import type { AnalyticsOverview } from "../types";
import { Badge, Card, EmptyState, ErrorBanner, PageHeader } from "../components/ui";

export function OverviewPage() {
  const [data, setData] = useState<AnalyticsOverview | null>(null);
  const [includeDemo, setIncludeDemo] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    setError(null);
    api
      .getAnalytics(includeDemo)
      .then(setData)
      .catch((err) => setError(err.message));
  }, [includeDemo]);

  return (
    <div>
      <PageHeader
        title="Overview"
        subtitle="Persisted execution analytics, latency percentiles, and estimated API spend"
        actions={
          <label className="flex cursor-pointer items-center gap-2 rounded-lg border border-[#252b3b] bg-[#12151e] px-3 py-1.5 text-xs text-slate-300">
            <input
              type="checkbox"
              checked={includeDemo}
              onChange={(e) => setIncludeDemo(e.target.checked)}
              className="accent-indigo-500"
            />
            Include Demo Data
          </label>
        }
      />

      <ErrorBanner message={error} />

      {!data ? (
        <div className="text-sm text-slate-400">Loading analytics...</div>
      ) : (
        <>
          {data.demo_calls > 0 && includeDemo && (
            <div className="mb-4 flex items-center gap-2 rounded-lg border border-violet-500/30 bg-violet-500/10 px-3 py-2 text-xs text-violet-200">
              <Badge tone="demo">DEMO + LIVE</Badge>
              <span>
                Showing {data.live_calls} live calls and {data.demo_calls} simulated demo calls. Uncheck "Include Demo Data" for live-only metrics.
              </span>
            </div>
          )}

          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <Card>
              <div className="text-xs font-medium text-slate-400">Total Model Calls</div>
              <div className="mt-1 text-2xl font-semibold">{data.total_calls}</div>
              <div className="mt-1 text-xs text-slate-400">
                Success {data.success_rate}% · Failed {data.failure_rate}%
              </div>
            </Card>
            <Card>
              <div className="text-xs font-medium text-slate-400">Estimated Spend (USD)</div>
              <div className="mt-1 text-2xl font-semibold">${data.total_estimated_spend_usd.toFixed(6)}</div>
              <div className="mt-1 text-xs text-slate-500">Based on configured model pricing</div>
            </Card>
            <Card>
              <div className="text-xs font-medium text-slate-400">Latency (Avg / P50 / P95)</div>
              <div className="mt-1 text-2xl font-semibold">{data.avg_latency_ms} ms</div>
              <div className="mt-1 text-xs text-slate-400">
                P50: {data.p50_latency_ms} ms · P95: {data.p95_latency_ms} ms
              </div>
            </Card>
            <Card>
              <div className="text-xs font-medium text-slate-400">Total Tokens</div>
              <div className="mt-1 text-2xl font-semibold">{data.total_tokens.toLocaleString()}</div>
              <div className="mt-1 text-xs text-slate-400">
                In: {data.total_input_tokens.toLocaleString()} · Out: {data.total_output_tokens.toLocaleString()}
              </div>
            </Card>
          </div>

          <Card className="mt-6">
            <h2 className="mb-3 text-sm font-semibold text-slate-200">Model-wise Cost &amp; Latency Breakdown</h2>
            {data.model_breakdown.length === 0 ? (
              <EmptyState title="No executions yet" description="Run a prompt in Playground or execute an Evaluation to see model metrics." />
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-left text-sm">
                  <thead className="border-b border-[#252b3b] text-xs uppercase text-slate-400">
                    <tr>
                      <th className="py-2 pr-4">Model</th>
                      <th className="py-2 pr-4">Calls</th>
                      <th className="py-2 pr-4">Failed</th>
                      <th className="py-2 pr-4">Avg Latency</th>
                      <th className="py-2 pr-4">Tokens (In / Out)</th>
                      <th className="py-2">Est. Cost</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[#1d2230]">
                    {data.model_breakdown.map((m) => (
                      <tr key={m.model_name}>
                        <td className="py-2.5 pr-4 font-mono text-xs text-slate-200">{m.model_name}</td>
                        <td className="py-2.5 pr-4">{m.calls}</td>
                        <td className="py-2.5 pr-4">
                          {m.failed > 0 ? <Badge tone="danger">{m.failed}</Badge> : <span className="text-slate-500">0</span>}
                        </td>
                        <td className="py-2.5 pr-4">{m.avg_latency_ms} ms</td>
                        <td className="py-2.5 pr-4 text-xs text-slate-400">
                          {m.input_tokens.toLocaleString()} / {m.output_tokens.toLocaleString()}
                        </td>
                        <td className="py-2.5 font-mono text-xs">${m.estimated_cost_usd.toFixed(6)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </Card>
        </>
      )}
    </div>
  );
}
