import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api/client";
import type { PlaygroundRunResponse, Prompt, ProviderConfig } from "../types";
import { Badge, Button, Card, ErrorBanner, PageHeader } from "../components/ui";

export function PlaygroundPage() {
  const [providers, setProviders] = useState<ProviderConfig[]>([]);
  const [prompts, setPrompts] = useState<Prompt[]>([]);
  const [providerId, setProviderId] = useState<string>("");
  const [modelName, setModelName] = useState("gpt-4o-mini");
  const [systemPrompt, setSystemPrompt] = useState("You are a concise, policy-grounded engineering assistant.");
  const [userPrompt, setUserPrompt] = useState("How should our client handle HTTP 429 rate limits?");
  const [temperature, setTemperature] = useState(0.2);
  const [maxTokens, setMaxTokens] = useState(512);
  const [redactSensitive, setRedactSensitive] = useState(false);
  const [streamMode, setStreamMode] = useState(false);
  const [streamText, setStreamText] = useState("");
  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState<PlaygroundRunResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [savePromptName, setSavePromptName] = useState("");
  const [saveMsg, setSaveMsg] = useState<string | null>(null);

  useEffect(() => {
    api.listProviders().then((list) => {
      setProviders(list);
      if (list[0]) {
        setProviderId(list[0].id);
        setModelName(list[0].default_model);
      }
    }).catch(() => {});
    api.listPrompts().then(setPrompts).catch(() => {});
  }, []);

  const selectedProvider = providers.find((p) => p.id === providerId);
  const modelOptions = selectedProvider?.available_models?.length
    ? selectedProvider.available_models
    : ["gpt-4o-mini", "gpt-4o", "llama-3.1-70b"];

  async function handleRun() {
    setError(null);
    setSaveMsg(null);
    setLoading(true);
    setResult(null);
    setStreamText("");

    try {
      if (streamMode) {
        const resp = await fetch("/api/playground/stream", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            provider_id: providerId || null,
            model_name: modelName,
            system_prompt: systemPrompt,
            user_prompt: userPrompt,
            temperature,
            max_tokens: maxTokens,
            stream: true,
          }),
        });
        if (!resp.body) throw new Error("Streaming not supported by browser.");
        const reader = resp.body.getReader();
        const decoder = new TextDecoder();
        let acc = "";
        while (true) {
          const { done, value } = await reader.read();
          if (done) break;
          const lines = decoder.decode(value).split("\n");
          for (const line of lines) {
            if (!line.startsWith("data:")) continue;
            const payload = line.slice(5).trim();
            if (payload === "[DONE]") break;
            const parsed = JSON.parse(payload);
            if (parsed.error) throw new Error(parsed.error);
            if (parsed.delta) {
              acc += parsed.delta;
              setStreamText(acc);
            }
          }
        }
      } else {
        const res = await api.runPlayground({
          provider_id: providerId || null,
          model_name: modelName,
          system_prompt: systemPrompt,
          user_prompt: userPrompt,
          temperature,
          max_tokens: maxTokens,
          redact_sensitive: redactSensitive,
        });
        setResult(res);
        if (res.status === "failed") {
          setError(`${res.error_type || "provider_error"}: ${res.error_message || "Execution failed"}`);
        }
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Execution failed");
    } finally {
      setLoading(false);
    }
  }

  async function handleSavePrompt() {
    if (!savePromptName.trim()) return;
    setError(null);
    try {
      const existing = prompts.find((p) => p.name.toLowerCase() === savePromptName.trim().toLowerCase());
      if (existing) {
        await api.createPromptVersion(existing.id, {
          system_prompt: systemPrompt,
          user_template: userPrompt,
          model_name: modelName,
          temperature,
          max_tokens: maxTokens,
          commit_message: "Saved from Playground",
        });
        setSaveMsg(`Saved new version to "${existing.name}"`);
      } else {
        const created = await api.createPrompt({
          name: savePromptName.trim(),
          description: "Created from Playground",
          initial_version: {
            system_prompt: systemPrompt,
            user_template: userPrompt,
            model_name: modelName,
            temperature,
            max_tokens: maxTokens,
            commit_message: "Initial version from Playground",
          },
        });
        setPrompts((prev) => [created, ...prev]);
        setSaveMsg(`Created prompt "${created.name}" v1`);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to save prompt");
    }
  }

  return (
    <div>
      <PageHeader
        title="Playground"
        subtitle="Execute prompts against configured providers, inspect latency/tokens/cost, and save prompt versions"
      />

      <ErrorBanner message={error} />

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        <Card className="space-y-4 lg:col-span-2">
          <div>
            <label className="mb-1 block text-xs font-medium text-slate-400">System Prompt</label>
            <textarea
              rows={4}
              value={systemPrompt}
              onChange={(e) => setSystemPrompt(e.target.value)}
              className="w-full rounded-lg border border-[#252b3b] bg-[#0b0d12] p-3 font-mono text-sm text-slate-100 focus:border-indigo-500 focus:outline-none"
            />
          </div>

          <div>
            <label className="mb-1 block text-xs font-medium text-slate-400">User Prompt</label>
            <textarea
              rows={5}
              value={userPrompt}
              onChange={(e) => setUserPrompt(e.target.value)}
              className="w-full rounded-lg border border-[#252b3b] bg-[#0b0d12] p-3 font-mono text-sm text-slate-100 focus:border-indigo-500 focus:outline-none"
            />
          </div>

          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-4 text-xs text-slate-300">
              <label className="flex cursor-pointer items-center gap-1.5">
                <input type="checkbox" checked={streamMode} onChange={(e) => setStreamMode(e.target.checked)} className="accent-indigo-500" />
                Stream response
              </label>
              <label className="flex cursor-pointer items-center gap-1.5">
                <input type="checkbox" checked={redactSensitive} onChange={(e) => setRedactSensitive(e.target.checked)} className="accent-indigo-500" />
                Redact PII in trace
              </label>
            </div>
            <Button onClick={handleRun} disabled={loading || !userPrompt.trim()}>
              {loading ? "Running..." : "Execute Prompt"}
            </Button>
          </div>

          {(result || streamText) && (
            <div className="rounded-lg border border-[#252b3b] bg-[#0b0d12] p-4">
              <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <span className="text-xs font-semibold uppercase text-slate-400">Output</span>
                  {result?.is_demo && <Badge tone="demo">Simulated Demo</Badge>}
                  {result && (
                    <Badge tone={result.status === "success" ? "success" : "danger"}>{result.status}</Badge>
                  )}
                </div>
                {result && (
                  <Link to={`/traces/${result.trace_id}`} className="text-xs text-indigo-400 hover:underline">
                    Inspect Trace ({result.request_id}) →
                  </Link>
                )}
              </div>
              <pre className="whitespace-pre-wrap font-mono text-sm text-slate-200">
                {streamMode ? streamText : result?.response_text || "(empty response)"}
              </pre>
              {result && (
                <div className="mt-3 flex flex-wrap gap-4 border-t border-[#1e2331] pt-2 text-xs text-slate-400">
                  <span>Latency: <strong className="text-slate-200">{result.latency_ms} ms</strong></span>
                  <span>Input tokens: <strong className="text-slate-200">{result.input_tokens}</strong></span>
                  <span>Output tokens: <strong className="text-slate-200">{result.output_tokens}</strong></span>
                  <span>Est. cost: <strong className="text-slate-200">${result.estimated_cost_usd.toFixed(6)}</strong></span>
                </div>
              )}
            </div>
          )}
        </Card>

        <div className="space-y-4">
          <Card className="space-y-3">
            <h2 className="text-sm font-semibold text-slate-200">Model Configuration</h2>
            <div>
              <label className="mb-1 block text-xs text-slate-400">Provider</label>
              <select
                value={providerId}
                onChange={(e) => {
                  setProviderId(e.target.value);
                  const found = providers.find((p) => p.id === e.target.value);
                  if (found) setModelName(found.default_model);
                }}
                className="w-full rounded-lg border border-[#252b3b] bg-[#0b0d12] px-3 py-2 text-sm text-slate-100"
              >
                {providers.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.name} ({p.provider_type})
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label className="mb-1 block text-xs text-slate-400">Model</label>
              <select
                value={modelName}
                onChange={(e) => setModelName(e.target.value)}
                className="w-full rounded-lg border border-[#252b3b] bg-[#0b0d12] px-3 py-2 text-sm text-slate-100"
              >
                {modelOptions.map((m) => (
                  <option key={m} value={m}>{m}</option>
                ))}
              </select>
            </div>

            <div>
              <label className="mb-1 block text-xs text-slate-400">Temperature: {temperature}</label>
              <input
                type="range"
                min={0}
                max={2}
                step={0.1}
                value={temperature}
                onChange={(e) => setTemperature(parseFloat(e.target.value))}
                className="w-full accent-indigo-500"
              />
            </div>

            <div>
              <label className="mb-1 block text-xs text-slate-400">Max Output Tokens</label>
              <input
                type="number"
                min={1}
                max={32768}
                value={maxTokens}
                onChange={(e) => setMaxTokens(parseInt(e.target.value || "512", 10))}
                className="w-full rounded-lg border border-[#252b3b] bg-[#0b0d12] px-3 py-2 text-sm text-slate-100"
              />
            </div>
          </Card>

          <Card className="space-y-3">
            <h2 className="text-sm font-semibold text-slate-200">Save as Prompt Version</h2>
            <input
              type="text"
              placeholder="Prompt name..."
              value={savePromptName}
              onChange={(e) => setSavePromptName(e.target.value)}
              className="w-full rounded-lg border border-[#252b3b] bg-[#0b0d12] px-3 py-2 text-sm text-slate-100"
            />
            <Button variant="secondary" className="w-full" onClick={handleSavePrompt} disabled={!savePromptName.trim()}>
              Save Version
            </Button>
            {saveMsg && <p className="text-xs text-emerald-400">{saveMsg}</p>}
          </Card>
        </div>
      </div>
    </div>
  );
}
