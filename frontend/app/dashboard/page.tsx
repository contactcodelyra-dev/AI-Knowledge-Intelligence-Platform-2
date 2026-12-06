"use client";

import React from "react";
import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { AlertCircle, BookOpen, Database, FileText, HardDrive, MessageSquare, Plus } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { useAuth } from "@/hooks/useAuth";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { formatBytes } from "@/lib/utils";
import { api } from "@/services/api";

export default function DashboardPage() {
  const { user } = useAuth();
  const { data, isLoading, error } = useQuery({
    queryKey: ["analytics-overview"],
    queryFn: api.getOverview,
  });

  return (
    <AppShell>
      <div className="space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <h1 className="text-2xl font-bold tracking-tight">Dashboard</h1>
            <p className="text-sm text-muted-foreground">
              Signed in as <span className="font-medium text-foreground">{user?.email}</span> · Real-time overview of your knowledge bases.
            </p>
          </div>
          <div className="flex gap-2">
            <Link href="/knowledge-bases">
              <Button variant="outline">
                <Plus className="h-4 w-4" /> New Knowledge Base
              </Button>
            </Link>
            <Link href="/chat">
              <Button>
                <MessageSquare className="h-4 w-4" /> Open AI Chat
              </Button>
            </Link>
          </div>
        </div>

        {error && (
          <div className="rounded-md border border-red-200 bg-red-50 p-4 text-sm text-red-700">
            Failed to load dashboard metrics: {(error as Error).message}
          </div>
        )}

        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {[
            { label: "Knowledge Bases", value: data?.total_knowledge_bases ?? 0, icon: BookOpen },
            { label: "Documents", value: data?.total_documents ?? 0, icon: FileText },
            { label: "Indexed Chunks", value: data?.total_chunks ?? 0, icon: Database },
            { label: "Conversations", value: data?.total_conversations ?? 0, icon: MessageSquare },
          ].map((stat) => {
            const Icon = stat.icon;
            return (
              <Card key={stat.label}>
                <CardHeader className="flex flex-row items-center justify-between pb-2">
                  <CardTitle className="text-sm font-medium text-muted-foreground">{stat.label}</CardTitle>
                  <Icon className="h-4 w-4 text-muted-foreground" />
                </CardHeader>
                <CardContent>
                  <div className="text-2xl font-bold">{isLoading ? "—" : stat.value.toLocaleString()}</div>
                </CardContent>
              </Card>
            );
          })}
        </div>

        <div className="grid gap-4 md:grid-cols-3">
          <Card>
            <CardHeader className="pb-2">
              <CardTitle className="text-sm font-medium text-muted-foreground flex items-center gap-2">
                <HardDrive className="h-4 w-4" /> Storage Used
              </CardTitle>
            </CardHeader>
            <CardContent>
              <div className="text-xl font-semibold">{isLoading ? "—" : formatBytes(data?.storage_used_bytes ?? 0)}</div>
            </CardContent>
          </Card>
          <Card>
            <CardHeader className="pb-2">
              <CardTitle className="text-sm font-medium text-muted-foreground">Processing Documents</CardTitle>
            </CardHeader>
            <CardContent>
              <div className="text-xl font-semibold">{isLoading ? "—" : data?.processing_documents ?? 0}</div>
            </CardContent>
          </Card>
          <Card>
            <CardHeader className="pb-2">
              <CardTitle className="text-sm font-medium text-muted-foreground flex items-center gap-2">
                <AlertCircle className="h-4 w-4 text-red-500" /> Failed Documents
              </CardTitle>
            </CardHeader>
            <CardContent>
              <div className="text-xl font-semibold">{isLoading ? "—" : data?.failed_documents ?? 0}</div>
            </CardContent>
          </Card>
        </div>

        <Card>
          <CardHeader>
            <CardTitle>Recent Document Activity</CardTitle>
            <CardDescription>Latest documents uploaded or ingested across your knowledge bases</CardDescription>
          </CardHeader>
          <CardContent>
            {!data?.recent_documents?.length ? (
              <p className="text-sm text-muted-foreground">No documents ingested yet. Create a knowledge base to get started.</p>
            ) : (
              <div className="divide-y divide-border">
                {data.recent_documents.map((doc) => (
                  <div key={doc.id} className="flex items-center justify-between py-3 text-sm">
                    <div className="min-w-0">
                      <Link href={`/knowledge-bases/${doc.knowledge_base_id}`} className="font-medium hover:underline truncate block">
                        {doc.filename}
                      </Link>
                      <span className="text-xs text-muted-foreground">
                        {doc.file_type} · {formatBytes(doc.file_size)} · {doc.chunk_count} chunks
                      </span>
                    </div>
                    <Badge
                      variant={
                        doc.status === "indexed"
                          ? "success"
                          : doc.status === "failed"
                          ? "danger"
                          : "warning"
                      }
                    >
                      {doc.status}
                    </Badge>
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
