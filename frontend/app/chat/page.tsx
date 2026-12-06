"use client";

import React, { Suspense, useEffect, useRef, useState } from "react";
import { useSearchParams } from "next/navigation";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import ReactMarkdown from "react-markdown";
import { BookOpen, Copy, FileText, MessageSquarePlus, Send, Trash2, X } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input, Textarea } from "@/components/ui/input";
import { api } from "@/services/api";
import type { ChatMessage, Citation } from "@/types";

function ChatWorkspace() {
  const searchParams = useSearchParams();
  const qc = useQueryClient();
  const initialKb = searchParams.get("kb") || "";

  const [selectedKbId, setSelectedKbId] = useState(initialKb);
  const [selectedConvId, setSelectedConvId] = useState<string | null>(null);
  const [input, setInput] = useState("");
  const [pendingQuery, setPendingQuery] = useState<string | null>(null);
  const [activeCitation, setActiveCitation] = useState<Citation | null>(null);
  const [copiedId, setCopiedId] = useState<string | null>(null);
  const [chatError, setChatError] = useState<string | null>(null);
  const inputRef = useRef<HTMLTextAreaElement | null>(null);

  const startNewConversation = () => {
    setSelectedConvId(null);
    setActiveCitation(null);
    setPendingQuery(null);
    setChatError(null);
    setTimeout(() => inputRef.current?.focus(), 0);
  };

  const { data: kbs = [] } = useQuery({
    queryKey: ["knowledge-bases"],
    queryFn: () => api.listKBs(),
  });

  useEffect(() => {
    if (!selectedKbId && kbs.length > 0) {
      setSelectedKbId(kbs[0].id);
    }
  }, [kbs, selectedKbId]);

  const { data: conversations = [] } = useQuery({
    queryKey: ["conversations", selectedKbId],
    queryFn: () => api.listConversations(selectedKbId || undefined),
    enabled: Boolean(selectedKbId),
  });

  const { data: activeConv } = useQuery({
    queryKey: ["conversation", selectedConvId],
    queryFn: () => api.getConversation(selectedConvId!),
    enabled: Boolean(selectedConvId),
  });

  const sendMut = useMutation({
    mutationFn: (queryText: string) =>
      api.sendChat({
        knowledge_base_id: selectedKbId,
        conversation_id: selectedConvId || undefined,
        query: queryText,
      }),
    onSuccess: (res) => {
      setChatError(null);
      setPendingQuery(null);
      setSelectedConvId(res.conversation_id);
      qc.invalidateQueries({ queryKey: ["conversations", selectedKbId] });
      qc.invalidateQueries({ queryKey: ["conversation", res.conversation_id] });
    },
    onError: (err: Error) => {
      setPendingQuery(null);
      setChatError(err.message);
    },
  });

  const deleteConvMut = useMutation({
    mutationFn: api.deleteConversation,
    onSuccess: () => {
      setSelectedConvId(null);
      qc.invalidateQueries({ queryKey: ["conversations", selectedKbId] });
    },
  });

  const handleSend = (e: React.FormEvent) => {
    e.preventDefault();
    if (!input.trim() || !selectedKbId || sendMut.isPending) return;
    const q = input.trim();
    setInput("");
    if (inputRef.current) {
      inputRef.current.style.height = "auto";
    }
    setPendingQuery(q);
    sendMut.mutate(q);
  };

  const messages: ChatMessage[] = activeConv?.messages || [];
  const lastMsg = messages[messages.length - 1];
  const showPending = Boolean(
    pendingQuery && !(lastMsg?.role === "user" && lastMsg?.content === pendingQuery)
  );

  return (
    <div className="flex h-[calc(100vh-7rem)] gap-4">
      {/* Left Sidebar: KB Selector + History */}
      <Card className="hidden w-72 flex-col p-3 lg:flex">
        <div className="space-y-2 border-b border-border pb-3">
          <label className="text-xs font-medium text-muted-foreground">Knowledge Base</label>
          <select
            className="w-full rounded-md border border-border bg-white px-2.5 py-2 text-sm"
            value={selectedKbId}
            onChange={(e) => {
              setSelectedKbId(e.target.value);
              setSelectedConvId(null);
              setActiveCitation(null);
            }}
          >
            {kbs.length === 0 && <option value="">No knowledge bases</option>}
            {kbs.map((kb) => (
              <option key={kb.id} value={kb.id}>
                {kb.name} ({kb.document_count} docs)
              </option>
            ))}
          </select>
          <Button
            size="sm"
            variant="outline"
            className="w-full"
            onClick={startNewConversation}
          >
            <MessageSquarePlus className="h-4 w-4" /> New Conversation
          </Button>
        </div>

        <div className="mt-3 flex-1 overflow-y-auto space-y-1">
          {conversations.map((c) => (
            <div
              key={c.id}
              className={`group flex items-center justify-between rounded-md px-2.5 py-2 text-xs cursor-pointer ${
                selectedConvId === c.id ? "bg-blue-50 text-primary font-medium" : "hover:bg-muted text-slate-700"
              }`}
              onClick={() => setSelectedConvId(c.id)}
            >
              <span className="truncate">{c.title}</span>
              <button
                className="opacity-0 group-hover:opacity-100 text-red-500 ml-2"
                onClick={(e) => {
                  e.stopPropagation();
                  deleteConvMut.mutate(c.id);
                }}
                title="Delete conversation"
              >
                <Trash2 className="h-3.5 w-3.5" />
              </button>
            </div>
          ))}
        </div>
      </Card>

      {/* Main Chat Panel */}
      <Card className="flex flex-1 flex-col overflow-hidden">
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-border px-4 py-3">
          <div className="flex items-center gap-2">
            <BookOpen className="h-4 w-4 text-primary shrink-0" />
            <span className="hidden text-sm font-semibold lg:inline">
              {kbs.find((k) => k.id === selectedKbId)?.name || "Select a Knowledge Base"}
            </span>
            <select
              className="rounded-md border border-border bg-white px-2 py-1 text-xs font-medium lg:hidden"
              value={selectedKbId}
              onChange={(e) => {
                setSelectedKbId(e.target.value);
                setSelectedConvId(null);
                setActiveCitation(null);
              }}
            >
              {kbs.length === 0 && <option value="">No knowledge bases</option>}
              {kbs.map((kb) => (
                <option key={kb.id} value={kb.id}>
                  {kb.name} ({kb.document_count})
                </option>
              ))}
            </select>
          </div>
          <div className="flex items-center gap-2">
            <Button
              size="sm"
              variant="outline"
              className="lg:hidden h-7 px-2 text-xs"
              onClick={startNewConversation}
            >
              <MessageSquarePlus className="h-3.5 w-3.5" /> New
            </Button>
            <Badge variant="secondary" className="hidden sm:inline-flex">LangGraph Agentic RAG</Badge>
          </div>
        </div>

        <div className="flex-1 overflow-y-auto p-4 space-y-4">
          {messages.length === 0 && !showPending ? (
            <div className="flex h-full flex-col items-center justify-center text-center text-sm text-muted-foreground">
              <p className="font-medium text-slate-700">Ask anything about your selected knowledge base</p>
              <p className="mt-1 max-w-md text-xs">
                Answers are grounded in your uploaded documents using hybrid search, Cross-Encoder reranking, and verified citations.
              </p>
            </div>
          ) : (
            messages.map((msg) => (
              <div key={msg.id} className={`flex flex-col ${msg.role === "user" ? "items-end" : "items-start"}`}>
                <div
                  className={`max-w-3xl rounded-lg px-4 py-3 text-sm ${
                    msg.role === "user" ? "bg-primary text-white" : "border border-border bg-slate-50 text-slate-900"
                  }`}
                >
                  {msg.role === "assistant" ? (
                    <div className="prose prose-sm max-w-none">
                      <ReactMarkdown>{msg.content}</ReactMarkdown>
                    </div>
                  ) : (
                    msg.content
                  )}
                </div>

                {msg.role === "assistant" && (
                  <div className="mt-2 flex flex-wrap items-center gap-2">
                    <Button
                      size="sm"
                      variant="ghost"
                      className="h-7 px-2 text-xs text-muted-foreground"
                      onClick={() => {
                        navigator.clipboard.writeText(msg.content);
                        setCopiedId(msg.id);
                        setTimeout(() => setCopiedId(null), 1500);
                      }}
                    >
                      <Copy className="h-3 w-3" /> {copiedId === msg.id ? "Copied" : "Copy"}
                    </Button>
                    {msg.citations?.map((cit, i) => (
                      <button
                        key={`${cit.chunk_id}-${i}`}
                        onClick={() => setActiveCitation(cit)}
                        className="inline-flex items-center gap-1 rounded-md border border-blue-200 bg-blue-50 px-2 py-1 text-xs font-medium text-blue-700 hover:bg-blue-100"
                      >
                        <FileText className="h-3 w-3" />
                        [{i + 1}] {cit.document_name}
                        {cit.page_number ? ` · p.${cit.page_number}` : ""}
                      </button>
                    ))}
                  </div>
                )}
              </div>
            ))
          )}
          {showPending && (
            <div className="flex flex-col items-end">
              <div className="max-w-3xl rounded-lg px-4 py-3 text-sm bg-primary text-white">
                {pendingQuery}
              </div>
            </div>
          )}
          {sendMut.isPending && (
            <div className="text-xs text-muted-foreground animate-pulse">
              Running hybrid retrieval, reranking, and grounding validation...
            </div>
          )}
          {chatError && (
            <div className="rounded-md border border-red-200 bg-red-50 p-3 text-xs text-red-700">{chatError}</div>
          )}
        </div>

        <form onSubmit={handleSend} className="flex items-end gap-2 border-t border-border p-3 bg-white">
          <Textarea
            ref={inputRef}
            rows={1}
            value={input}
            onChange={(e) => {
              setInput(e.target.value);
              e.target.style.height = "auto";
              e.target.style.height = `${Math.min(e.target.scrollHeight, 160)}px`;
            }}
            onKeyDown={(e) => {
              if (e.key === "Enter" && !e.shiftKey) {
                e.preventDefault();
                handleSend(e);
              }
            }}
            placeholder={
              selectedKbId
                ? "Ask a question about your documents... (Enter to send, Shift+Enter for new line)"
                : "Create a knowledge base first"
            }
            disabled={!selectedKbId || sendMut.isPending}
            className="min-h-[40px] max-h-[160px] resize-none py-2 leading-relaxed"
          />
          <Button type="submit" className="h-10 shrink-0" disabled={!selectedKbId || !input.trim() || sendMut.isPending}>
            <Send className="h-4 w-4" />
          </Button>
        </form>
      </Card>

      {/* Citation Viewer: side panel on xl+, modal overlay on smaller screens */}
      {activeCitation && (
        <div className="fixed inset-0 z-50 flex items-end sm:items-center justify-center bg-black/40 p-4 xl:static xl:z-auto xl:bg-transparent xl:p-0">
          <Card className="w-full max-w-md xl:w-80 flex flex-col p-4 max-h-[80vh] xl:max-h-full">
            <div className="flex items-center justify-between border-b border-border pb-2">
              <span className="text-sm font-semibold">Source Citation</span>
              <button onClick={() => setActiveCitation(null)} aria-label="Close Citation">
                <X className="h-4 w-4 text-muted-foreground" />
              </button>
            </div>
            <div className="mt-3 space-y-2 text-xs overflow-y-auto">
              <div>
                <span className="text-muted-foreground">Document:</span>
                <div className="font-medium text-slate-900">{activeCitation.document_name}</div>
              </div>
              {activeCitation.page_number !== null && activeCitation.page_number !== undefined && (
                <div>
                  <span className="text-muted-foreground">Page:</span>{" "}
                  <span className="font-medium">{activeCitation.page_number}</span>
                </div>
              )}
              {activeCitation.score !== null && activeCitation.score !== undefined && (
                <div>
                  <span className="text-muted-foreground">Relevance Score:</span>{" "}
                  <span className="font-medium">{activeCitation.score}</span>
                </div>
              )}
              <div className="pt-2">
                <span className="text-muted-foreground">Retrieved Passage:</span>
                <div className="mt-1 rounded-md border border-border bg-slate-50 p-3 text-slate-700 leading-relaxed max-h-72 overflow-y-auto">
                  {activeCitation.relevant_text}
                </div>
              </div>
            </div>
          </Card>
        </div>
      )}
    </div>
  );
}

export default function ChatPage() {
  return (
    <AppShell>
      <Suspense fallback={<div className="text-sm text-muted-foreground">Loading chat...</div>}>
        <ChatWorkspace />
      </Suspense>
    </AppShell>
  );
}
