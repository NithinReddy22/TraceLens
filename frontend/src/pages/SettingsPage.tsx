import { useEffect, useState } from "react";
import { api } from "../api/client";
import type { PricingConfig, ProviderConfig } from "../types";
import { Badge, Button, Card, ErrorBanner, PageHeader } from "../components/ui";

export function SettingsPage() {
  const [providers, setProviders] = useState<ProviderConfig[]>([]);
  const [pricing, setPricing] = useState<PricingConfig[]>([]);
  const [name, setName] = useState("OpenAI Primary");
  const [providerType, setProviderType] = useState<"openai_compatible" | "mock">("openai_compatible");
  const [baseUrl, setBaseUrl] = useState("https://api.openai.com/v1");
  const [apiKey, setApiKey] = useState("");
  const [defaultModel, setDefaultModel] = useState("gpt-4o-mini");

  const [priceModel, setPriceModel] = useState("gpt-4o-mini");
  const [inCost, setInCost] = useState(0.15);
  const [outCost, setOutCost] = useState(0.6);
  const [error, setError] = useState<string | null>(null);
  const [msg, setMsg] = useState<string | null>(null);

  const load = () => {
    Promise.all([api.listProviders(), api.listPricing()])
      .then(([p, pr]) => {
        setProviders(p);
        setPricing(pr);
      })
      .catch((e) => setError(e.message));
  };

  useEffect(() => {
    load();
  }, []);

  async function handleSaveProvider() {
    setError(null);
    setMsg(null);
    try {
      await api.saveProvider({
        name: name.trim(),
        provider_type: providerType,
        base_url: baseUrl.trim(),
        api_key: apiKey.trim(),
        default_model: defaultModel.trim(),
        available_models: [defaultModel.trim(), "gpt-4o", "gpt-4o-mini"],
        is_active: true,
      });
      setApiKey("");
      setMsg("Provider saved securely (API key encrypted server-side and never exposed).");
      load();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to save provider");
    }
  }

  async function handleSavePricing() {
    setError(null);
    setMsg(null);
    try {
      await api.upsertPricing({
        model_name: priceModel.trim(),
        provider_name: "openai_compatible",
        input_cost_per_1m: inCost,
        output_cost_per_1m: outCost,
      });
      setMsg(`Updated pricing for ${priceModel}.`);
      load();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to update pricing");
    }
  }

  return (
    <div>
      <PageHeader title="Settings & Providers" subtitle="Configure OpenAI-compatible API providers and model pricing metadata" />
      <ErrorBanner message={error} />
      {msg && <div className="mb-4 rounded-lg border border-emerald-500/40 bg-emerald-500/10 px-4 py-2 text-sm text-emerald-300">{msg}</div>}

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <Card className="space-y-3">
          <h2 className="text-sm font-semibold">Add / Update LLM Provider</h2>
          <input type="text" value={name} onChange={(e) => setName(e.target.value)} placeholder="Provider name" className="w-full rounded-lg border border-[#252b3b] bg-[#0b0d12] px-3 py-2 text-sm" />
          <select value={providerType} onChange={(e) => setProviderType(e.target.value as "openai_compatible" | "mock")} className="w-full rounded-lg border border-[#252b3b] bg-[#0b0d12] px-3 py-2 text-sm">
            <option value="openai_compatible">OpenAI-Compatible API</option>
            <option value="mock">Mock Provider (Local / Demo)</option>
          </select>
          <input type="text" value={baseUrl} onChange={(e) => setBaseUrl(e.target.value)} placeholder="Base URL" className="w-full rounded-lg border border-[#252b3b] bg-[#0b0d12] px-3 py-2 text-sm" />
          <input type="password" value={apiKey} onChange={(e) => setApiKey(e.target.value)} placeholder="API Key (stored encrypted server-side)" className="w-full rounded-lg border border-[#252b3b] bg-[#0b0d12] px-3 py-2 text-sm" />
          <input type="text" value={defaultModel} onChange={(e) => setDefaultModel(e.target.value)} placeholder="Default model" className="w-full rounded-lg border border-[#252b3b] bg-[#0b0d12] px-3 py-2 text-sm" />
          <Button onClick={handleSaveProvider}>Save Provider</Button>

          <div className="space-y-2 pt-3">
            <div className="text-xs font-semibold uppercase text-slate-400">Configured Providers</div>
            {providers.map((p) => (
              <div key={p.id} className="flex items-center justify-between rounded-lg border border-[#252b3b] bg-[#0b0d12] p-2.5 text-xs">
                <div>
                  <div className="font-medium text-slate-200">{p.name}</div>
                  <div className="text-slate-400">{p.base_url} · Key: {p.masked_api_key || "(none)"}</div>
                </div>
                <Badge tone={p.provider_type === "mock" ? "demo" : "success"}>{p.provider_type}</Badge>
              </div>
            ))}
          </div>
        </Card>

        <Card className="space-y-3">
          <h2 className="text-sm font-semibold">Model Pricing Configuration (Estimated USD / 1M tokens)</h2>
          <div className="grid grid-cols-3 gap-2">
            <input type="text" value={priceModel} onChange={(e) => setPriceModel(e.target.value)} placeholder="Model" className="rounded-lg border border-[#252b3b] bg-[#0b0d12] px-3 py-2 text-sm" />
            <input type="number" step="0.01" value={inCost} onChange={(e) => setInCost(parseFloat(e.target.value || "0"))} placeholder="Input $/1M" className="rounded-lg border border-[#252b3b] bg-[#0b0d12] px-3 py-2 text-sm" />
            <input type="number" step="0.01" value={outCost} onChange={(e) => setOutCost(parseFloat(e.target.value || "0"))} placeholder="Output $/1M" className="rounded-lg border border-[#252b3b] bg-[#0b0d12] px-3 py-2 text-sm" />
          </div>
          <Button variant="secondary" onClick={handleSavePricing}>Save Pricing</Button>

          <div className="space-y-2 pt-3">
            {pricing.map((pr) => (
              <div key={pr.id} className="flex items-center justify-between rounded-lg border border-[#252b3b] bg-[#0b0d12] p-2.5 text-xs">
                <span className="font-mono text-slate-200">{pr.model_name}</span>
                <span className="text-slate-400">
                  In: ${pr.input_cost_per_1m}/1M · Out: ${pr.output_cost_per_1m}/1M
                </span>
              </div>
            ))}
          </div>
        </Card>
      </div>
    </div>
  );
}
