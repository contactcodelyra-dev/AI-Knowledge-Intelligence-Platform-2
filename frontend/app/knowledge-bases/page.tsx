"use client";

import React, { useState } from "react";
import Link from "next/link";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { BookOpen, Plus, Search, Trash2 } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input, Textarea } from "@/components/ui/input";
import { formatBytes } from "@/lib/utils";
import { api } from "@/services/api";

export default function KnowledgeBasesPage() {
  const qc = useQueryClient();
  const [search, setSearch] = useState("");
  const [showCreate, setShowCreate] = useState(false);
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [chunkSize, setChunkSize] = useState(700);
  const [chunkOverlap, setChunkOverlap] = useState(100);
  const [formError, setFormError] = useState<string | null>(null);

  const { data: kbs = [], isLoading } = useQuery({
    queryKey: ["knowledge-bases", search],
    queryFn: () => api.listKBs(search || undefined),
  });

  const createMutation = useMutation({
    mutationFn: api.createKB,
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["knowledge-bases"] });
      setShowCreate(false);
      setName("");
      setDescription("");
      setFormError(null);
    },
    onError: (err: Error) => setFormError(err.message),
  });

  const deleteMutation = useMutation({
    mutationFn: api.deleteKB,
    onSuccess: () => qc.invalidateQueries({ queryKey: ["knowledge-bases"] }),
  });

  const handleCreate = (e: React.FormEvent) => {
    e.preventDefault();
    if (!name.trim()) return;
    createMutation.mutate({ name, description, chunk_size: chunkSize, chunk_overlap: chunkOverlap });
  };

  return (
    <AppShell>
      <div className="space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <h1 className="text-2xl font-bold tracking-tight">Knowledge Bases</h1>
            <p className="text-sm text-muted-foreground">Organize documents, websites, and notes into private RAG collections.</p>
          </div>
          <Button onClick={() => setShowCreate(!showCreate)}>
            <Plus className="h-4 w-4" /> Create Knowledge Base
          </Button>
        </div>

        {showCreate && (
          <Card>
            <CardHeader>
              <CardTitle>New Knowledge Base</CardTitle>
              <CardDescription>Configure chunking defaults and metadata for your collection.</CardDescription>
            </CardHeader>
            <CardContent>
              <form onSubmit={handleCreate} className="space-y-4">
                {formError && <div className="rounded-md bg-red-50 p-3 text-xs text-red-700">{formError}</div>}
                <div className="grid gap-4 sm:grid-cols-2">
                  <div className="space-y-1.5">
                    <label className="text-xs font-medium">Name</label>
                    <Input required value={name} onChange={(e) => setName(e.target.value)} placeholder="e.g., Engineering Architecture Docs" />
                  </div>
                  <div className="grid grid-cols-2 gap-3">
                    <div className="space-y-1.5">
                      <label className="text-xs font-medium">Chunk Size (tokens)</label>
                      <Input type="number" min={100} max={4000} value={chunkSize} onChange={(e) => setChunkSize(Number(e.target.value))} />
                    </div>
                    <div className="space-y-1.5">
                      <label className="text-xs font-medium">Overlap (tokens)</label>
                      <Input type="number" min={0} max={1000} value={chunkOverlap} onChange={(e) => setChunkOverlap(Number(e.target.value))} />
                    </div>
                  </div>
                </div>
                <div className="space-y-1.5">
                  <label className="text-xs font-medium">Description</label>
                  <Textarea value={description} onChange={(e) => setDescription(e.target.value)} placeholder="Describe what documents live here..." />
                </div>
                <div className="flex gap-2">
                  <Button type="submit" disabled={createMutation.isPending}>
                    {createMutation.isPending ? "Creating..." : "Create"}
                  </Button>
                  <Button type="button" variant="outline" onClick={() => setShowCreate(false)}>
                    Cancel
                  </Button>
                </div>
              </form>
            </CardContent>
          </Card>
        )}

        <div className="relative max-w-sm">
          <Search className="absolute left-3 top-2.5 h-4 w-4 text-muted-foreground" />
          <Input className="pl-9" placeholder="Search knowledge bases..." value={search} onChange={(e) => setSearch(e.target.value)} />
        </div>

        {isLoading ? (
          <div className="text-sm text-muted-foreground">Loading knowledge bases...</div>
        ) : kbs.length === 0 ? (
          <Card>
            <CardContent className="py-12 text-center text-sm text-muted-foreground">
              No knowledge bases found. Click &quot;Create Knowledge Base&quot; to add one.
            </CardContent>
          </Card>
        ) : (
          <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-3">
            {kbs.map((kb) => (
              <Card key={kb.id} className="flex flex-col justify-between">
                <CardHeader>
                  <div className="flex items-start justify-between gap-2">
                    <div className="flex items-center gap-2">
                      <BookOpen className="h-4 w-4 text-primary" />
                      <Link href={`/knowledge-bases/${kb.id}`} className="font-semibold hover:underline">
                        {kb.name}
                      </Link>
                    </div>
                    <Badge variant={kb.indexing_status === "ready" ? "success" : kb.indexing_status === "processing" ? "warning" : "danger"}>
                      {kb.indexing_status}
                    </Badge>
                  </div>
                  <CardDescription className="line-clamp-2">{kb.description || "No description provided."}</CardDescription>
                </CardHeader>
                <CardContent className="space-y-3">
                  <div className="grid grid-cols-3 gap-2 rounded-md bg-slate-50 p-2.5 text-center text-xs">
                    <div>
                      <div className="font-semibold">{kb.document_count}</div>
                      <div className="text-muted-foreground">Docs</div>
                    </div>
                    <div>
                      <div className="font-semibold">{kb.total_chunks}</div>
                      <div className="text-muted-foreground">Chunks</div>
                    </div>
                    <div>
                      <div className="font-semibold">{formatBytes(kb.storage_bytes)}</div>
                      <div className="text-muted-foreground">Storage</div>
                    </div>
                  </div>
                  <div className="flex items-center justify-between pt-1">
                    <Link href={`/knowledge-bases/${kb.id}`}>
                      <Button size="sm" variant="outline">Manage Documents</Button>
                    </Link>
                    <Button
                      size="sm"
                      variant="ghost"
                      className="text-red-600 hover:text-red-700 hover:bg-red-50"
                      onClick={() => {
                        if (confirm(`Delete "${kb.name}" and all its documents?`)) {
                          deleteMutation.mutate(kb.id);
                        }
                      }}
                    >
                      <Trash2 className="h-4 w-4" />
                    </Button>
                  </div>
                </CardContent>
              </Card>
            ))}
          </div>
        )}
      </div>
    </AppShell>
  );
}
