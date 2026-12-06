"use client";

import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Download, Play, Plus } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input, Textarea } from "@/components/ui/input";
import { api } from "@/services/api";

const MODES = [
  { id: "semantic", label: "Semantic Only" },
  { id: "keyword", label: "Keyword Only" },
  { id: "hybrid", label: "Hybrid (RRF)" },
  { id: "hybrid_rerank", label: "Hybrid + Reranking" },
  { id: "agentic_rag", label: "Agentic RAG" },
];

export default function EvaluationsPage() {
  const qc = useQueryClient();
  const [showNewDs, setShowNewDs] = useState(false);
  const [dsName, setDsName] = useState("");
  const [dsKbId, setDsKbId] = useState("");
  const [rawJson, setRawJson] = useState(
    JSON.stringify([{ question: "What is the main architecture?", ground_truth: "Hybrid RAG with Supabase pgvector and LangGraph." }], null, 2)
  );
  const [selectedDsId, setSelectedDsId] = useState("");
  const [selectedModes, setSelectedModes] = useState<string[]>(["hybrid_rerank", "agentic_rag"]);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const { data: kbs = [] } = useQuery({ queryKey: ["knowledge-bases"], queryFn: () => api.listKBs() });
  const { data: datasets = [] } = useQuery({ queryKey: ["eval-datasets"], queryFn: api.listDatasets });
  const { data: runs = [] } = useQuery({
    queryKey: ["eval-runs"],
    queryFn: api.listEvaluations,
    refetchInterval: (q) => (q.state.data?.some((r) => r.status === "pending" || r.status === "running") ? 3000 : false),
  });

  const createDsMut = useMutation({
    mutationFn: api.createDataset,
    onSuccess: (ds) => {
      setShowNewDs(false);
      setSelectedDsId(ds.id);
      setErrorMsg(null);
      qc.invalidateQueries({ queryKey: ["eval-datasets"] });
    },
    onError: (e: Error) => setErrorMsg(e.message),
  });

  const runMut = useMutation({
    mutationFn: () => api.startEvaluation(selectedDsId || datasets[0]?.id, selectedModes),
    onSuccess: () => {
      setErrorMsg(null);
      qc.invalidateQueries({ queryKey: ["eval-runs"] });
    },
    onError: (e: Error) => setErrorMsg(e.message),
  });

  const handleCreateDataset = (e: React.FormEvent) => {
    e.preventDefault();
    try {
      const items = JSON.parse(rawJson);
      createDsMut.mutate({
        knowledge_base_id: dsKbId || kbs[0]?.id,
        name: dsName,
        description: "RAGAS evaluation dataset",
        items,
      });
    } catch {
      setErrorMsg("Invalid JSON format for evaluation items.");
    }
  };

  const chartData = runs
    .filter((r) => r.status === "completed" && Object.keys(r.metrics).length > 0)
    .map((r) => ({
      mode: r.mode,
      faithfulness: r.metrics.faithfulness ?? 0,
      answer_relevancy: r.metrics.answer_relevancy ?? 0,
      context_precision: r.metrics.context_precision ?? 0,
      context_recall: r.metrics.context_recall ?? 0,
    }));

  const exportRuns = () => {
    const blob = new Blob([JSON.stringify(runs, null, 2)], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "ragas-evaluation-report.json";
    a.click();
    URL.revokeObjectURL(url);
  };

  return (
    <AppShell>
      <div className="space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <h1 className="text-2xl font-bold tracking-tight">RAGAS Evaluation & Benchmarks</h1>
            <p className="text-sm text-muted-foreground">Measure Faithfulness, Answer Relevancy, Context Precision, and Context Recall.</p>
          </div>
          <div className="flex gap-2">
            <Button variant="outline" onClick={exportRuns} disabled={runs.length === 0}>
              <Download className="h-4 w-4" /> Export Report
            </Button>
            <Button onClick={() => setShowNewDs(!showNewDs)}>
              <Plus className="h-4 w-4" /> New Dataset
            </Button>
          </div>
        </div>

        {errorMsg && <div className="rounded-md bg-red-50 p-3 text-xs text-red-700 border border-red-200">{errorMsg}</div>}

        {showNewDs && (
          <Card>
            <CardHeader>
              <CardTitle>Create Evaluation Dataset</CardTitle>
              <CardDescription>Provide JSON array of objects with `question` and `ground_truth`.</CardDescription>
            </CardHeader>
            <CardContent>
              <form onSubmit={handleCreateDataset} className="space-y-3">
                <div className="grid gap-3 sm:grid-cols-2">
                  <Input required placeholder="Dataset name" value={dsName} onChange={(e) => setDsName(e.target.value)} />
                  <select
                    className="rounded-md border border-border bg-white px-3 py-2 text-sm"
                    value={dsKbId || kbs[0]?.id || ""}
                    onChange={(e) => setDsKbId(e.target.value)}
                  >
                    {kbs.map((kb) => (
                      <option key={kb.id} value={kb.id}>
                        {kb.name}
                      </option>
                    ))}
                  </select>
                </div>
                <Textarea rows={6} className="font-mono text-xs" value={rawJson} onChange={(e) => setRawJson(e.target.value)} />
                <Button type="submit" disabled={createDsMut.isPending}>
                  Save Dataset
                </Button>
              </form>
            </CardContent>
          </Card>
        )}

        <Card>
          <CardHeader>
            <CardTitle>Run Benchmark</CardTitle>
            <CardDescription>Compare retrieval strategies on a selected evaluation dataset.</CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            <div className="grid gap-4 md:grid-cols-2">
              <div className="space-y-1.5">
                <label className="text-xs font-medium">Dataset</label>
                <select
                  className="w-full rounded-md border border-border bg-white px-3 py-2 text-sm"
                  value={selectedDsId || datasets[0]?.id || ""}
                  onChange={(e) => setSelectedDsId(e.target.value)}
                >
                  {datasets.length === 0 && <option value="">No datasets available</option>}
                  {datasets.map((d) => (
                    <option key={d.id} value={d.id}>
                      {d.name} ({d.items.length} questions)
                    </option>
                  ))}
                </select>
              </div>
              <div className="space-y-1.5">
                <label className="text-xs font-medium">Retrieval Modes</label>
                <div className="flex flex-wrap gap-2">
                  {MODES.map((m) => {
                    const checked = selectedModes.includes(m.id);
                    return (
                      <button
                        key={m.id}
                        type="button"
                        onClick={() =>
                          setSelectedModes((prev) =>
                            checked ? prev.filter((x) => x !== m.id) : [...prev, m.id]
                          )
                        }
                        className={`rounded-md border px-2.5 py-1 text-xs font-medium ${
                          checked ? "border-primary bg-blue-50 text-primary" : "border-border bg-white text-slate-600"
                        }`}
                      >
                        {m.label}
                      </button>
                    );
                  })}
                </div>
              </div>
            </div>
            <Button disabled={datasets.length === 0 || selectedModes.length === 0 || runMut.isPending} onClick={() => runMut.mutate()}>
              <Play className="h-4 w-4" /> Run RAGAS Evaluation
            </Button>
          </CardContent>
        </Card>

        {chartData.length > 0 && (
          <Card>
            <CardHeader>
              <CardTitle>Strategy Comparison</CardTitle>
            </CardHeader>
            <CardContent className="h-80">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={chartData}>
                  <CartesianGrid strokeDasharray="3 3" />
                  <XAxis dataKey="mode" />
                  <YAxis domain={[0, 1]} />
                  <Tooltip />
                  <Legend />
                  <Bar dataKey="faithfulness" fill="#2563eb" />
                  <Bar dataKey="answer_relevancy" fill="#10b981" />
                  <Bar dataKey="context_precision" fill="#f59e0b" />
                  <Bar dataKey="context_recall" fill="#8b5cf6" />
                </BarChart>
              </ResponsiveContainer>
            </CardContent>
          </Card>
        )}

        <Card>
          <CardHeader>
            <CardTitle>Evaluation History</CardTitle>
          </CardHeader>
          <CardContent>
            {runs.length === 0 ? (
              <p className="text-sm text-muted-foreground">No evaluation runs executed yet.</p>
            ) : (
              <div className="divide-y divide-border">
                {runs.map((r) => (
                  <div key={r.id} className="py-3 flex flex-wrap items-center justify-between gap-2 text-sm">
                    <div>
                      <span className="font-semibold">{r.mode}</span>
                      {r.error_message && <p className="text-xs text-red-600 mt-0.5">{r.error_message}</p>}
                    </div>
                    <div className="flex items-center gap-3">
                      {r.status === "completed" &&
                        Object.entries(r.metrics).map(([k, v]) => (
                          <span key={k} className="text-xs text-muted-foreground">
                            {k}: <strong className="text-foreground">{v}</strong>
                          </span>
                        ))}
                      <Badge variant={r.status === "completed" ? "success" : r.status === "failed" ? "danger" : "warning"}>
                        {r.status}
                      </Badge>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </CardContent>
        </Card>
      </div>
    </AppShell>
  );
}
