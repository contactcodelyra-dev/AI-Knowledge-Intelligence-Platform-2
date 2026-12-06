import { supabase } from "@/lib/supabase";
import type {
  AnalyticsOverview,
  AnalyticsUsage,
  Conversation,
  DocumentItem,
  EvaluationDataset,
  EvaluationRun,
  KnowledgeBase,
  UserSettings,
} from "@/types";

const API_BASE = (process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000") + "/api/v1";

async function getAuthHeaders(): Promise<Record<string, string>> {
  const { data } = await supabase.auth.getSession();
  const token = data.session?.access_token;
  if (!token) {
    throw new Error("Not authenticated. Please log in.");
  }
  return { Authorization: `Bearer ${token}` };
}

async function apiFetch<T>(path: string, init: RequestInit = {}): Promise<T> {
  const authHeaders = await getAuthHeaders();
  const headers: Record<string, string> = {
    ...authHeaders,
    ...(init.headers as Record<string, string> | undefined),
  };
  if (!(init.body instanceof FormData) && !headers["Content-Type"]) {
    headers["Content-Type"] = "application/json";
  }

  const res = await fetch(`${API_BASE}${path}`, { ...init, headers });
  if (!res.ok) {
    const errBody = await res.json().catch(() => ({ detail: res.statusText }));
    throw new Error(errBody.detail || `Request failed (${res.status})`);
  }
  if (res.status === 204) return undefined as T;
  return res.json();
}

export const api = {
  // Knowledge Bases
  listKBs: (q?: string) => apiFetch<KnowledgeBase[]>(`/knowledge-bases${q ? `?q=${encodeURIComponent(q)}` : ""}`),
  getKB: (id: string) => apiFetch<KnowledgeBase>(`/knowledge-bases/${id}`),
  createKB: (data: { name: string; description: string; chunk_size?: number; chunk_overlap?: number }) =>
    apiFetch<KnowledgeBase>("/knowledge-bases", { method: "POST", body: JSON.stringify(data) }),
  updateKB: (id: string, data: Partial<{ name: string; description: string }>) =>
    apiFetch<KnowledgeBase>(`/knowledge-bases/${id}`, { method: "PATCH", body: JSON.stringify(data) }),
  deleteKB: (id: string) => apiFetch<void>(`/knowledge-bases/${id}`, { method: "DELETE" }),

  // Documents
  listDocuments: (kbId: string) => apiFetch<DocumentItem[]>(`/knowledge-bases/${kbId}/documents`),
  uploadDocuments: (kbId: string, files: File[]) => {
    const fd = new FormData();
    files.forEach((f) => fd.append("files", f));
    return apiFetch<DocumentItem[]>(`/knowledge-bases/${kbId}/documents`, { method: "POST", body: fd });
  },
  ingestUrl: (kbId: string, url: string, title?: string) =>
    apiFetch<DocumentItem>(`/knowledge-bases/${kbId}/urls`, { method: "POST", body: JSON.stringify({ url, title }) }),
  ingestText: (kbId: string, title: string, content: string) =>
    apiFetch<DocumentItem>(`/knowledge-bases/${kbId}/text`, { method: "POST", body: JSON.stringify({ title, content }) }),
  retryDocument: (docId: string) => apiFetch<DocumentItem>(`/documents/${docId}/retry`, { method: "POST" }),
  reindexDocument: (docId: string) => apiFetch<DocumentItem>(`/documents/${docId}/reindex`, { method: "POST" }),
  deleteDocument: (docId: string) => apiFetch<void>(`/documents/${docId}`, { method: "DELETE" }),

  // Chat & Conversations
  listConversations: (kbId?: string) =>
    apiFetch<Conversation[]>(`/conversations${kbId ? `?knowledge_base_id=${kbId}` : ""}`),
  getConversation: (id: string) => apiFetch<Conversation>(`/conversations/${id}`),
  renameConversation: (id: string, title: string) =>
    apiFetch<Conversation>(`/conversations/${id}`, { method: "PATCH", body: JSON.stringify({ title }) }),
  deleteConversation: (id: string) => apiFetch<void>(`/conversations/${id}`, { method: "DELETE" }),
  sendChat: (payload: { knowledge_base_id: string; conversation_id?: string; query: string; rerank?: boolean }) =>
    apiFetch<{ conversation_id: string; message: Conversation["messages"][0]; workflow_trace: Record<string, unknown> }>(
      "/chat",
      { method: "POST", body: JSON.stringify({ ...payload, stream: false }) }
    ),

  // Evaluations
  listDatasets: () => apiFetch<EvaluationDataset[]>("/evaluations/datasets"),
  createDataset: (data: {
    knowledge_base_id: string;
    name: string;
    description: string;
    items: Array<{ question: string; ground_truth: string }>;
  }) => apiFetch<EvaluationDataset>("/evaluations/datasets", { method: "POST", body: JSON.stringify(data) }),
  listEvaluations: () => apiFetch<EvaluationRun[]>("/evaluations"),
  startEvaluation: (dataset_id: string, modes: string[]) =>
    apiFetch<EvaluationRun[]>("/evaluations", { method: "POST", body: JSON.stringify({ dataset_id, modes }) }),

  // Analytics & Settings
  getOverview: () => apiFetch<AnalyticsOverview>("/analytics/overview"),
  getUsage: () => apiFetch<AnalyticsUsage>("/analytics/usage"),
  getSettings: () => apiFetch<UserSettings>("/settings"),
  updateSettings: (data: Partial<UserSettings>) =>
    apiFetch<UserSettings>("/settings", { method: "PATCH", body: JSON.stringify(data) }),
};
