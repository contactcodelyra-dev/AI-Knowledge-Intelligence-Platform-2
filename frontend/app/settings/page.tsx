"use client";

import React, { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AppShell } from "@/components/AppShell";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { api } from "@/services/api";

export default function SettingsPage() {
  const qc = useQueryClient();
  const { data: settings } = useQuery({ queryKey: ["user-settings"], queryFn: api.getSettings });

  const [fullName, setFullName] = useState("");
  const [preferredModel, setPreferredModel] = useState("gemini-3.6-flash");
  const [temperature, setTemperature] = useState(0.2);
  const [rerankerEnabled, setRerankerEnabled] = useState(true);
  const [savedMsg, setSavedMsg] = useState<string | null>(null);

  useEffect(() => {
    if (settings) {
      setFullName(settings.full_name || "");
      setPreferredModel(settings.preferred_model);
      setTemperature(settings.temperature);
      setRerankerEnabled(settings.retrieval_settings?.reranker_enabled ?? true);
    }
  }, [settings]);

  const updateMut = useMutation({
    mutationFn: api.updateSettings,
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["user-settings"] });
      setSavedMsg("Settings saved successfully.");
      setTimeout(() => setSavedMsg(null), 2500);
    },
  });

  const handleSave = (e: React.FormEvent) => {
    e.preventDefault();
    updateMut.mutate({
      full_name: fullName,
      preferred_model: preferredModel,
      temperature,
      retrieval_settings: {
        ...(settings?.retrieval_settings || {
          semantic_top_k: 20,
          keyword_top_k: 20,
          rrf_k: 60,
          rerank_top_k: 5,
          chunk_size: 700,
          chunk_overlap: 100,
        }),
        reranker_enabled: rerankerEnabled,
      },
    });
  };

  return (
    <AppShell>
      <div className="max-w-2xl space-y-6">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Settings & Profile</h1>
          <p className="text-sm text-muted-foreground">Configure your profile, LLM preferences, and retrieval parameters.</p>
        </div>

        <Card>
          <CardHeader>
            <CardTitle>AI & Retrieval Preferences</CardTitle>
            <CardDescription>
              Note: When using Google Gemini, retrieved context passages are sent to Google Gemini API for answer generation.
            </CardDescription>
          </CardHeader>
          <CardContent>
            <form onSubmit={handleSave} className="space-y-4">
              {savedMsg && <div className="rounded-md bg-emerald-50 p-3 text-xs text-emerald-700">{savedMsg}</div>}
              <div className="space-y-1.5">
                <label className="text-xs font-medium">Full Name</label>
                <Input value={fullName} onChange={(e) => setFullName(e.target.value)} />
              </div>
              <div className="grid gap-4 sm:grid-cols-2">
                <div className="space-y-1.5">
                  <label className="text-xs font-medium">Preferred Gemini Model</label>
                  <select
                    className="w-full rounded-md border border-border bg-white px-3 py-2 text-sm"
                    value={preferredModel}
                    onChange={(e) => setPreferredModel(e.target.value)}
                  >
                    <option value="gemini-3.6-flash">gemini-3.6-flash (Recommended)</option>
                    <option value="gemini-3.5-flash-lite">gemini-3.5-flash-lite (Fastest)</option>
                    <option value="gemini-3-flash-preview">gemini-3-flash-preview</option>
                    <option value="gemini-3.1-pro-preview">gemini-3.1-pro-preview (Most Capable)</option>
                  </select>
                </div>
                <div className="space-y-1.5">
                  <label className="text-xs font-medium">Temperature (0.0 – 1.0)</label>
                  <Input
                    type="number"
                    step="0.1"
                    min="0"
                    max="1"
                    value={temperature}
                    onChange={(e) => setTemperature(Number(e.target.value))}
                  />
                </div>
              </div>
              <label className="flex items-center gap-2 text-sm">
                <input
                  type="checkbox"
                  checked={rerankerEnabled}
                  onChange={(e) => setRerankerEnabled(e.target.checked)}
                />
                Enable Cross-Encoder Reranking (BAAI/bge-reranker-base)
              </label>
              <Button type="submit" disabled={updateMut.isPending}>
                {updateMut.isPending ? "Saving..." : "Save Preferences"}
              </Button>
            </form>
          </CardContent>
        </Card>
      </div>
    </AppShell>
  );
}
