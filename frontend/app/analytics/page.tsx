"use client";

import React from "react";
import { useQuery } from "@tanstack/react-query";
import { CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { AppShell } from "@/components/AppShell";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { api } from "@/services/api";

export default function AnalyticsPage() {
  const { data: usage, isLoading } = useQuery({
    queryKey: ["analytics-usage"],
    queryFn: api.getUsage,
  });

  return (
    <AppShell>
      <div className="space-y-6">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Operational Analytics</h1>
          <p className="text-sm text-muted-foreground">Retrieval, reranking, and LLM response latency metrics.</p>
        </div>

        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {[
            { label: "Total Queries", value: usage?.total_queries ?? 0 },
            { label: "Avg Retrieval (ms)", value: usage?.avg_retrieval_latency_ms ?? 0 },
            { label: "Avg Reranking (ms)", value: usage?.avg_reranking_latency_ms ?? 0 },
            { label: "Avg Total Latency (ms)", value: usage?.avg_total_latency_ms ?? 0 },
          ].map((m) => (
            <Card key={m.label}>
              <CardHeader className="pb-2">
                <CardTitle className="text-sm font-medium text-muted-foreground">{m.label}</CardTitle>
              </CardHeader>
              <CardContent>
                <div className="text-2xl font-bold">{isLoading ? "—" : m.value}</div>
              </CardContent>
            </Card>
          ))}
        </div>

        <Card>
          <CardHeader>
            <CardTitle>Daily Query Volume & Latency</CardTitle>
            <CardDescription>Recorded from live RAG chat executions</CardDescription>
          </CardHeader>
          <CardContent className="h-80">
            {!usage?.daily_usage?.length ? (
              <div className="flex h-full items-center justify-center text-sm text-muted-foreground">
                No query telemetry recorded yet.
              </div>
            ) : (
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={usage.daily_usage}>
                  <CartesianGrid strokeDasharray="3 3" />
                  <XAxis dataKey="date" />
                  <YAxis />
                  <Tooltip />
                  <Line type="monotone" dataKey="queries" stroke="#2563eb" strokeWidth={2} />
                  <Line type="monotone" dataKey="avg_latency_ms" stroke="#10b981" strokeWidth={2} />
                </LineChart>
              </ResponsiveContainer>
            )}
          </CardContent>
        </Card>
      </div>
    </AppShell>
  );
}
