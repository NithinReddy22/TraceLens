import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { api } from "../api/client";
import type { Trace } from "../types";
import { Badge, Card, ErrorBanner, PageHeader } from "../components/ui";

export function TraceDetailPage() {
  const { traceId } = useParams<{ traceId: string }>();
  const [trace, setTrace] = useState<Trace | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!traceId) return;
    api.getTrace(traceId).then(setTrace).catch((e) => setError(e.message));
  }, [traceId]);

  return (
    <div>
      <PageHeader
        title="Trace Inspection"
        subtitle={trace ? `Request ${trace.request_id}` : "Loading trace..."}
        actions={
          <Link to="/traces" className="text-sm text-indigo-400 hover:underline">
            ← Back to Traces
          </Link>
        }
      />
      <ErrorBanner message={error} />

      {trace && (
        <div className="space-y-4">
          <Card className="grid grid-cols-2 gap-4 md:grid-cols-5">
            <div>
              <div className="text-xs text-slate-400">Status</div>
              <div className="mt-1">
                <Badge tone={trace.execution.status === "success" ? "success" : "danger"}>{trace.execution.status}</Badge>
              </div>
            </div>
            <div>
              <div className="text-xs text-slate-400">Provider / Model</div>
              <div className="mt-1 font-mono text-xs">{trace.execution.provider_name} / {trace.execution.model_name}</div>
            </div>
            <div>
              <div className="text-xs text-slate-400">Latency</div>
              <div className="mt-1 text-sm font-semibold">{trace.execution.latency_ms} ms</div>
            </div>
            <div>
              <div className="text-xs text-slate-400">Tokens (In / Out)</div>
              <div className="mt-1 text-sm">{trace.execution.input_tokens} / {trace.execution.output_tokens}</div>
            </div>
            <div>
              <div className="text-xs text-slate-400">Estimated Cost</div>
              <div className="mt-1 font-mono text-sm">${trace.execution.estimated_cost_usd.toFixed(6)}</div>
            </div>
          </Card>

          {trace.execution.error_message && (
            <Card className="border-rose-500/40 bg-rose-500/10">
              <div className="text-xs font-semibold uppercase text-rose-300">{trace.execution.error_type || "error"}</div>
              <div className="mt-1 text-sm text-rose-200">{trace.execution.error_message}</div>
            </Card>
          )}

          <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
            <Card>
              <h2 className="mb-2 text-xs font-semibold uppercase text-slate-400">System Prompt</h2>
              <pre className="whitespace-pre-wrap font-mono text-xs text-slate-300">{trace.execution.system_prompt || "(empty)"}</pre>
            </Card>
            <Card>
              <h2 className="mb-2 text-xs font-semibold uppercase text-slate-400">User Prompt</h2>
              <pre className="whitespace-pre-wrap font-mono text-xs text-slate-300">{trace.execution.user_prompt}</pre>
            </Card>
          </div>

          <Card>
            <h2 className="mb-2 text-xs font-semibold uppercase text-slate-400">Model Response</h2>
            <pre className="whitespace-pre-wrap font-mono text-sm text-slate-200">{trace.execution.response_text || "(no response)"}</pre>
          </Card>

          <Card>
            <h2 className="mb-2 text-xs font-semibold uppercase text-slate-400">Execution Spans &amp; Metadata</h2>
            <pre className="overflow-x-auto font-mono text-xs text-slate-400">
              {JSON.stringify({ spans: trace.spans, metadata: trace.metadata_json, redacted: trace.redacted }, null, 2)}
            </pre>
          </Card>
        </div>
      )}
    </div>
  );
}
