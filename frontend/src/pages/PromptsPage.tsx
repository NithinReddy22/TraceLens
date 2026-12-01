import { useEffect, useState } from "react";
import { api } from "../api/client";
import type { Prompt, PromptVersion } from "../types";
import { Badge, Button, Card, EmptyState, ErrorBanner, PageHeader } from "../components/ui";

export function PromptsPage() {
  const [prompts, setPrompts] = useState<Prompt[]>([]);
  const [selectedId, setSelectedId] = useState<string>("");
  const [compareA, setCompareA] = useState<string>("");
  const [compareB, setCompareB] = useState<string>("");
  const [newName, setNewName] = useState("");
  const [newSystem, setNewSystem] = useState("");
  const [newTemplate, setNewTemplate] = useState("{{input}}");
  const [error, setError] = useState<string | null>(null);

  const load = () =>
    api
      .listPrompts()
      .then((list) => {
        setPrompts(list);
        if (list[0] && !selectedId) setSelectedId(list[0].id);
      })
      .catch((e) => setError(e.message));

  useEffect(() => {
    load();
  }, []);

  const selected = prompts.find((p) => p.id === selectedId);

  async function handleCreatePrompt() {
    if (!newName.trim()) return;
    setError(null);
    try {
      const created = await api.createPrompt({
        name: newName.trim(),
        description: "",
        initial_version: {
          system_prompt: newSystem,
          user_template: newTemplate,
          model_name: "gpt-4o-mini",
          temperature: 0.2,
          max_tokens: 512,
          commit_message: "Initial version",
        },
      });
      setNewName("");
      setNewSystem("");
      setPrompts((prev) => [created, ...prev]);
      setSelectedId(created.id);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to create prompt");
    }
  }

  async function handleRestore(version: PromptVersion) {
    if (!selected) return;
    setError(null);
    try {
      await api.restorePromptVersion(selected.id, version.id);
      load();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to restore version");
    }
  }

  const verA = selected?.versions.find((v) => v.id === compareA);
  const verB = selected?.versions.find((v) => v.id === compareB);

  return (
    <div>
      <PageHeader title="Prompts & Version History" subtitle="Manage reusable prompt templates, inspect revisions, compare versions, and restore" />
      <ErrorBanner message={error} />

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        <div className="space-y-4">
          <Card className="space-y-2.5">
            <h2 className="text-sm font-semibold">New Prompt</h2>
            <input
              type="text"
              placeholder="Prompt name"
              value={newName}
              onChange={(e) => setNewName(e.target.value)}
              className="w-full rounded-lg border border-[#252b3b] bg-[#0b0d12] px-3 py-1.5 text-sm"
            />
            <textarea
              rows={3}
              placeholder="System prompt..."
              value={newSystem}
              onChange={(e) => setNewSystem(e.target.value)}
              className="w-full rounded-lg border border-[#252b3b] bg-[#0b0d12] p-2.5 font-mono text-xs"
            />
            <Button className="w-full" onClick={handleCreatePrompt} disabled={!newName.trim()}>
              Create Prompt
            </Button>
          </Card>

          <Card className="space-y-2">
            <h2 className="text-sm font-semibold">Saved Prompts</h2>
            {prompts.length === 0 ? (
              <EmptyState title="No prompts" description="Create your first prompt above." />
            ) : (
              prompts.map((p) => (
                <button
                  key={p.id}
                  onClick={() => {
                    setSelectedId(p.id);
                    setCompareA("");
                    setCompareB("");
                  }}
                  className={`w-full rounded-lg border p-2.5 text-left transition ${
                    p.id === selectedId ? "border-indigo-500/60 bg-[#1a1f2e]" : "border-[#252b3b] bg-[#0b0d12] hover:border-slate-600"
                  }`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-sm font-medium">{p.name}</span>
                    {p.is_demo && <Badge tone="demo">DEMO</Badge>}
                  </div>
                  <div className="mt-1 text-xs text-slate-400">{p.versions.length} version(s)</div>
                </button>
              ))
            )}
          </Card>
        </div>

        <div className="space-y-4 lg:col-span-2">
          {!selected ? (
            <EmptyState title="Select a prompt" description="Choose a prompt on the left to inspect its version history." />
          ) : (
            <>
              <Card>
                <div className="mb-3 flex items-center justify-between">
                  <h2 className="text-base font-semibold">{selected.name} — Versions</h2>
                  {selected.versions.length >= 2 && (
                    <div className="flex items-center gap-2 text-xs">
                      <select
                        value={compareA}
                        onChange={(e) => setCompareA(e.target.value)}
                        className="rounded border border-[#252b3b] bg-[#0b0d12] px-2 py-1"
                      >
                        <option value="">Compare A...</option>
                        {selected.versions.map((v) => (
                          <option key={v.id} value={v.id}>v{v.version_number}</option>
                        ))}
                      </select>
                      <span>vs</span>
                      <select
                        value={compareB}
                        onChange={(e) => setCompareB(e.target.value)}
                        className="rounded border border-[#252b3b] bg-[#0b0d12] px-2 py-1"
                      >
                        <option value="">Compare B...</option>
                        {selected.versions.map((v) => (
                          <option key={v.id} value={v.id}>v{v.version_number}</option>
                        ))}
                      </select>
                    </div>
                  )}
                </div>

                <div className="space-y-3">
                  {selected.versions.map((v) => (
                    <div key={v.id} className="rounded-lg border border-[#252b3b] bg-[#0b0d12] p-3">
                      <div className="mb-2 flex items-center justify-between">
                        <div className="flex items-center gap-2">
                          <Badge tone="info">v{v.version_number}</Badge>
                          <span className="text-xs text-slate-300">{v.commit_message}</span>
                        </div>
                        <div className="flex items-center gap-2">
                          <span className="font-mono text-xs text-slate-400">{v.model_name} · temp={v.temperature}</span>
                          <Button variant="secondary" className="px-2 py-1 text-xs" onClick={() => handleRestore(v)}>
                            Restore
                          </Button>
                        </div>
                      </div>
                      <pre className="whitespace-pre-wrap font-mono text-xs text-slate-300">{v.system_prompt}</pre>
                    </div>
                  ))}
                </div>
              </Card>

              {verA && verB && (
                <Card>
                  <h3 className="mb-3 text-sm font-semibold">Side-by-Side Version Diff (v{verA.version_number} vs v{verB.version_number})</h3>
                  <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
                    <div className="rounded border border-[#252b3b] bg-[#0b0d12] p-3">
                      <div className="mb-1 text-xs font-semibold text-indigo-300">v{verA.version_number} (temp={verA.temperature})</div>
                      <pre className="whitespace-pre-wrap font-mono text-xs text-slate-300">{verA.system_prompt}</pre>
                    </div>
                    <div className="rounded border border-[#252b3b] bg-[#0b0d12] p-3">
                      <div className="mb-1 text-xs font-semibold text-emerald-300">v{verB.version_number} (temp={verB.temperature})</div>
                      <pre className="whitespace-pre-wrap font-mono text-xs text-slate-300">{verB.system_prompt}</pre>
                    </div>
                  </div>
                </Card>
              )}
            </>
          )}
        </div>
      </div>
    </div>
  );
}
