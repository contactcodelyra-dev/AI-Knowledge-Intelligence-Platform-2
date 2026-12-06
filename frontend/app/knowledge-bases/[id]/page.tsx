"use client";

import React, { useState } from "react";
import { useParams } from "next/navigation";
import Link from "next/link";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, FileUp, Globe, RefreshCw, RotateCcw, Trash2, Type } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input, Textarea } from "@/components/ui/input";
import { formatBytes } from "@/lib/utils";
import { api } from "@/services/api";

export default function KnowledgeBaseDetailPage() {
  const params = useParams<{ id: string }>();
  const kbId = params.id;
  const qc = useQueryClient();

  const [tab, setTab] = useState<"file" | "url" | "text">("file");
  const [files, setFiles] = useState<File[]>([]);
  const [url, setUrl] = useState("");
  const [urlTitle, setUrlTitle] = useState("");
  const [textTitle, setTextTitle] = useState("");
  const [textContent, setTextContent] = useState("");
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const { data: kb } = useQuery({
    queryKey: ["kb", kbId],
    queryFn: () => api.getKB(kbId),
  });

  const { data: docs = [], isLoading: docsLoading } = useQuery({
    queryKey: ["kb-docs", kbId],
    queryFn: () => api.listDocuments(kbId),
    refetchInterval: (query) => {
      const list = query.state.data || [];
      return list.some((d) => d.status === "uploaded" || d.status === "processing") ? 2500 : false;
    },
  });

  const uploadMut = useMutation({
    mutationFn: (selected: File[]) => api.uploadDocuments(kbId, selected),
    onSuccess: () => {
      setFiles([]);
      setErrorMsg(null);
      qc.invalidateQueries({ queryKey: ["kb-docs", kbId] });
      qc.invalidateQueries({ queryKey: ["kb", kbId] });
    },
    onError: (e: Error) => setErrorMsg(e.message),
  });

  const urlMut = useMutation({
    mutationFn: () => api.ingestUrl(kbId, url, urlTitle || undefined),
    onSuccess: () => {
      setUrl("");
      setUrlTitle("");
      setErrorMsg(null);
      qc.invalidateQueries({ queryKey: ["kb-docs", kbId] });
    },
    onError: (e: Error) => setErrorMsg(e.message),
  });

  const textMut = useMutation({
    mutationFn: () => api.ingestText(kbId, textTitle, textContent),
    onSuccess: () => {
      setTextTitle("");
      setTextContent("");
      setErrorMsg(null);
      qc.invalidateQueries({ queryKey: ["kb-docs", kbId] });
    },
    onError: (e: Error) => setErrorMsg(e.message),
  });

  const retryMut = useMutation({
    mutationFn: api.retryDocument,
    onSuccess: () => qc.invalidateQueries({ queryKey: ["kb-docs", kbId] }),
  });

  const reindexMut = useMutation({
    mutationFn: api.reindexDocument,
    onSuccess: () => qc.invalidateQueries({ queryKey: ["kb-docs", kbId] }),
  });

  const deleteMut = useMutation({
    mutationFn: api.deleteDocument,
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["kb-docs", kbId] });
      qc.invalidateQueries({ queryKey: ["kb", kbId] });
    },
  });

  return (
    <AppShell>
      <div className="space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div className="space-y-1">
            <Link href="/knowledge-bases" className="inline-flex items-center gap-1 text-xs text-muted-foreground hover:text-foreground">
              <ArrowLeft className="h-3.5 w-3.5" /> Back to Knowledge Bases
            </Link>
            <h1 className="text-2xl font-bold tracking-tight">{kb?.name || "Knowledge Base"}</h1>
            <p className="text-sm text-muted-foreground">{kb?.description}</p>
          </div>
          <Link href={`/chat?kb=${kbId}`}>
            <Button>Ask Questions in Chat</Button>
          </Link>
        </div>

        <Card>
          <CardHeader>
            <CardTitle>Ingest Knowledge</CardTitle>
            <CardDescription>
              Upload PDF, DOCX, PPTX, TXT, Markdown, CSV, XLSX, JSON, JSONL, HTML, XML, RTF, EPUB, or add a public URL / plain text.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            <div className="flex gap-2 border-b border-border pb-3">
              <Button size="sm" variant={tab === "file" ? "default" : "outline"} onClick={() => setTab("file")}>
                <FileUp className="h-4 w-4" /> Upload Files
              </Button>
              <Button size="sm" variant={tab === "url" ? "default" : "outline"} onClick={() => setTab("url")}>
                <Globe className="h-4 w-4" /> Website URL
              </Button>
              <Button size="sm" variant={tab === "text" ? "default" : "outline"} onClick={() => setTab("text")}>
                <Type className="h-4 w-4" /> Plain Text
              </Button>
            </div>

            {errorMsg && <div className="rounded-md bg-red-50 p-3 text-xs text-red-700 border border-red-200">{errorMsg}</div>}

            {tab === "file" && (
              <div className="space-y-3">
                <Input
                  type="file"
                  multiple
                  accept=".pdf,.docx,.pptx,.txt,.md,.markdown,.csv,.xlsx,.json,.jsonl,.html,.htm,.xml,.rtf,.epub"
                  onChange={(e) => setFiles(Array.from(e.target.files || []))}
                />
                <Button disabled={files.length === 0 || uploadMut.isPending} onClick={() => uploadMut.mutate(files)}>
                  {uploadMut.isPending ? "Uploading..." : `Upload ${files.length || ""} File(s)`}
                </Button>
              </div>
            )}

            {tab === "url" && (
              <div className="space-y-3">
                <Input placeholder="https://docs.example.com/guide" value={url} onChange={(e) => setUrl(e.target.value)} />
                <Input placeholder="Optional title" value={urlTitle} onChange={(e) => setUrlTitle(e.target.value)} />
                <Button disabled={!url.trim() || urlMut.isPending} onClick={() => urlMut.mutate()}>
                  {urlMut.isPending ? "Ingesting URL..." : "Ingest Website"}
                </Button>
              </div>
            )}

            {tab === "text" && (
              <div className="space-y-3">
                <Input placeholder="Note title" value={textTitle} onChange={(e) => setTextTitle(e.target.value)} />
                <Textarea rows={5} placeholder="Paste text content..." value={textContent} onChange={(e) => setTextContent(e.target.value)} />
                <Button disabled={!textTitle.trim() || textContent.length < 10 || textMut.isPending} onClick={() => textMut.mutate()}>
                  {textMut.isPending ? "Ingesting..." : "Ingest Text"}
                </Button>
              </div>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Documents ({docs.length})</CardTitle>
          </CardHeader>
          <CardContent>
            {docsLoading ? (
              <p className="text-sm text-muted-foreground">Loading documents...</p>
            ) : docs.length === 0 ? (
              <p className="text-sm text-muted-foreground">No documents uploaded yet.</p>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-left text-sm">
                  <thead className="border-b border-border text-xs text-muted-foreground">
                    <tr>
                      <th className="py-2 pr-4">Filename</th>
                      <th className="py-2 pr-4">Format</th>
                      <th className="py-2 pr-4">Size</th>
                      <th className="py-2 pr-4">Chunks</th>
                      <th className="py-2 pr-4">Status</th>
                      <th className="py-2 text-right">Actions</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-border">
                    {docs.map((doc) => (
                      <tr key={doc.id}>
                        <td className="py-3 pr-4">
                          <div className="font-medium">{doc.filename}</div>
                          {doc.processing_error && <div className="text-xs text-red-600">{doc.processing_error}</div>}
                        </td>
                        <td className="py-3 pr-4 text-xs text-muted-foreground">{doc.file_type}</td>
                        <td className="py-3 pr-4 text-xs">{formatBytes(doc.file_size)}</td>
                        <td className="py-3 pr-4 text-xs">{doc.chunk_count}</td>
                        <td className="py-3 pr-4">
                          <Badge variant={doc.status === "indexed" ? "success" : doc.status === "failed" ? "danger" : "warning"}>
                            {doc.status} {doc.status === "processing" ? `(${doc.processing_progress}%)` : ""}
                          </Badge>
                        </td>
                        <td className="py-3 text-right space-x-1">
                          {doc.status === "failed" && (
                            <Button size="sm" variant="outline" onClick={() => retryMut.mutate(doc.id)} title="Retry">
                              <RotateCcw className="h-3.5 w-3.5" />
                            </Button>
                          )}
                          {(doc.status === "indexed" || doc.status === "uploaded") && (
                            <Button size="sm" variant="outline" onClick={() => reindexMut.mutate(doc.id)} title="Process / Reindex">
                              <RefreshCw className="h-3.5 w-3.5" />
                            </Button>
                          )}
                          <Button
                            size="sm"
                            variant="ghost"
                            className="text-red-600"
                            onClick={() => {
                              if (confirm(`Delete "${doc.filename}" and all its vector chunks?`)) {
                                deleteMut.mutate(doc.id);
                              }
                            }}
                            title="Delete"
                          >
                            <Trash2 className="h-3.5 w-3.5" />
                          </Button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </CardContent>
        </Card>
      </div>
    </AppShell>
  );
}
