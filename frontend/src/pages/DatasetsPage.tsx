import { useEffect, useState } from "react";
import { api } from "../api/client";
import type { Dataset } from "../types";
import { Badge, Button, Card, EmptyState, ErrorBanner, PageHeader } from "../components/ui";

export function DatasetsPage() {
  const [datasets, setDatasets] = useState<Dataset[]>([]);
  const [selectedId, setSelectedId] = useState("");
  const [dsName, setDsName] = useState("");
  const [dsDesc, setDsDesc] = useState("");
  const [tcInput, setTcInput] = useState("");
  const [tcExpected, setTcExpected] = useState("");
  const [tcContext, setTcContext] = useState("");
  const [tcTags, setTcTags] = useState("");
  const [error, setError] = useState<string | null>(null);

  const load = () =>
    api
      .listDatasets()
      .then((list) => {
        setDatasets(list);
        if (list[0] && !selectedId) setSelectedId(list[0].id);
      })
      .catch((e) => setError(e.message));

  useEffect(() => {
    load();
  }, []);

  const selected = datasets.find((d) => d.id === selectedId);

  async function handleCreateDataset() {
    if (!dsName.trim()) return;
    setError(null);
    try {
      const created = await api.createDataset({ name: dsName.trim(), description: dsDesc, test_cases: [] });
      setDsName("");
      setDsDesc("");
      setDatasets((prev) => [created, ...prev]);
      setSelectedId(created.id);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to create dataset");
    }
  }

  async function handleAddTestCase() {
    if (!selected || !tcInput.trim()) return;
    setError(null);
    try {
      await api.addTestCase(selected.id, {
        input_prompt: tcInput.trim(),
        expected_answer: tcExpected.trim(),
        reference_context: tcContext.trim() || undefined,
        tags: tcTags.split(",").map((s) => s.trim()).filter(Boolean),
      });
      setTcInput("");
      setTcExpected("");
      setTcContext("");
      setTcTags("");
      load();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to add test case");
    }
  }

  async function handleCsvUpload(file: File) {
    if (!selected) return;
    setError(null);
    try {
      await api.importDatasetCsv(selected.id, file);
      load();
    } catch (e) {
      setError(e instanceof Error ? e.message : "CSV import failed");
    }
  }

  return (
    <div>
      <PageHeader title="Datasets & Test Cases" subtitle="Create evaluation suites, add test cases, and import/export CSV" />
      <ErrorBanner message={error} />

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        <div className="space-y-4">
          <Card className="space-y-2.5">
            <h2 className="text-sm font-semibold">New Dataset</h2>
            <input
              type="text"
              placeholder="Dataset name"
              value={dsName}
              onChange={(e) => setDsName(e.target.value)}
              className="w-full rounded-lg border border-[#252b3b] bg-[#0b0d12] px-3 py-1.5 text-sm"
            />
            <input
              type="text"
              placeholder="Description (optional)"
              value={dsDesc}
              onChange={(e) => setDsDesc(e.target.value)}
              className="w-full rounded-lg border border-[#252b3b] bg-[#0b0d12] px-3 py-1.5 text-sm"
            />
            <Button className="w-full" onClick={handleCreateDataset} disabled={!dsName.trim()}>
              Create Dataset
            </Button>
          </Card>

          <Card className="space-y-2">
            <h2 className="text-sm font-semibold">Available Datasets</h2>
            {datasets.map((d) => (
              <button
                key={d.id}
                onClick={() => setSelectedId(d.id)}
                className={`w-full rounded-lg border p-2.5 text-left transition ${
                  d.id === selectedId ? "border-indigo-500/60 bg-[#1a1f2e]" : "border-[#252b3b] bg-[#0b0d12]"
                }`}
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="text-sm font-medium">{d.name}</span>
                  {d.is_demo && <Badge tone="demo">DEMO</Badge>}
                </div>
                <div className="mt-1 text-xs text-slate-400">
                  {d.test_cases.length} cases · rev {d.revision}
                </div>
              </button>
            ))}
          </Card>
        </div>

        <div className="space-y-4 lg:col-span-2">
          {!selected ? (
            <EmptyState title="Select a dataset" description="Pick a dataset on the left to manage test cases." />
          ) : (
            <>
              <Card className="space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <h2 className="text-base font-semibold">{selected.name}</h2>
                    <p className="text-xs text-slate-400">Revision {selected.revision} · {selected.test_cases.length} test cases</p>
                  </div>
                  <div className="flex items-center gap-2">
                    <label className="cursor-pointer rounded-lg border border-[#2e364a] bg-[#1c2130] px-3 py-1.5 text-xs font-medium text-slate-200 hover:bg-[#252b3b]">
                      Import CSV
                      <input
                        type="file"
                        accept=".csv"
                        className="hidden"
                        onChange={(e) => {
                          if (e.target.files?.[0]) handleCsvUpload(e.target.files[0]);
                        }}
                      />
                    </label>
                    <a
                      href={`/api/datasets/${selected.id}/export-csv`}
                      className="rounded-lg border border-[#2e364a] bg-[#1c2130] px-3 py-1.5 text-xs font-medium text-slate-200 hover:bg-[#252b3b]"
                    >
                      Export CSV
                    </a>
                  </div>
                </div>

                <div className="grid grid-cols-1 gap-2 rounded-lg border border-[#252b3b] bg-[#0b0d12] p-3 md:grid-cols-2">
                  <input
                    type="text"
                    placeholder="Input question / prompt *"
                    value={tcInput}
                    onChange={(e) => setTcInput(e.target.value)}
                    className="rounded border border-[#252b3b] bg-[#12151e] px-2.5 py-1.5 text-xs"
                  />
                  <input
                    type="text"
                    placeholder="Expected answer"
                    value={tcExpected}
                    onChange={(e) => setTcExpected(e.target.value)}
                    className="rounded border border-[#252b3b] bg-[#12151e] px-2.5 py-1.5 text-xs"
                  />
                  <input
                    type="text"
                    placeholder="Reference context (optional)"
                    value={tcContext}
                    onChange={(e) => setTcContext(e.target.value)}
                    className="rounded border border-[#252b3b] bg-[#12151e] px-2.5 py-1.5 text-xs"
                  />
                  <div className="flex gap-2">
                    <input
                      type="text"
                      placeholder="Tags (comma-separated)"
                      value={tcTags}
                      onChange={(e) => setTcTags(e.target.value)}
                      className="flex-1 rounded border border-[#252b3b] bg-[#12151e] px-2.5 py-1.5 text-xs"
                    />
                    <Button onClick={handleAddTestCase} disabled={!tcInput.trim()} className="text-xs">
                      Add Case
                    </Button>
                  </div>
                </div>

                <div className="space-y-2">
                  {selected.test_cases.map((tc) => (
                    <div key={tc.id} className="rounded-lg border border-[#252b3b] bg-[#0b0d12] p-3 text-xs">
                      <div className="font-medium text-slate-200">{tc.input_prompt}</div>
                      <div className="mt-1 text-slate-400">Expected: {tc.expected_answer || "(none)"}</div>
                      {tc.reference_context && <div className="mt-1 text-slate-500">Context: {tc.reference_context}</div>}
                      {tc.tags.length > 0 && (
                        <div className="mt-1.5 flex gap-1.5">
                          {tc.tags.map((t) => (
                            <Badge key={t}>{t}</Badge>
                          ))}
                        </div>
                      )}
                    </div>
                  ))}
                </div>
              </Card>
            </>
          )}
        </div>
      </div>
    </div>
  );
}
