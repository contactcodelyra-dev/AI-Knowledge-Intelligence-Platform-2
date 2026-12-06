export interface KnowledgeBase {
  id: string;
  user_id: string;
  name: string;
  description: string;
  embedding_model: string;
  chunk_size: number;
  chunk_overlap: number;
  document_count: number;
  total_chunks: number;
  storage_bytes: number;
  indexing_status: string;
  created_at: string;
  updated_at: string;
}

export interface DocumentItem {
  id: string;
  knowledge_base_id: string;
  user_id: string;
  filename: string;
  file_type: string;
  mime_type?: string;
  file_size: number;
  storage_path?: string;
  source_url?: string;
  status: "uploaded" | "processing" | "indexed" | "failed" | "deleting";
  processing_progress: number;
  processing_error?: string;
  chunk_count: number;
  metadata: Record<string, unknown>;
  created_at: string;
  updated_at: string;
}

export interface Citation {
  document_id: string;
  document_name: string;
  knowledge_base_id: string;
  chunk_id: string;
  page_number?: number | null;
  source_url?: string | null;
  relevant_text: string;
  score?: number | null;
}

export interface ChatMessage {
  id: string;
  conversation_id: string;
  role: "user" | "assistant" | "system";
  content: string;
  citations: Citation[];
  metadata: Record<string, unknown>;
  created_at: string;
}

export interface Conversation {
  id: string;
  user_id: string;
  knowledge_base_id: string;
  title: string;
  created_at: string;
  updated_at: string;
  messages: ChatMessage[];
}

export interface EvaluationDataset {
  id: string;
  user_id: string;
  knowledge_base_id: string;
  name: string;
  description: string;
  items: Array<{ question: string; ground_truth: string; reference_contexts?: string[] }>;
  created_at: string;
}

export interface EvaluationRun {
  id: string;
  user_id: string;
  dataset_id: string;
  mode: string;
  status: "pending" | "running" | "completed" | "failed";
  metrics: Record<string, number>;
  results: Array<Record<string, unknown>>;
  configuration: Record<string, unknown>;
  error_message?: string;
  created_at: string;
  completed_at?: string;
}

export interface AnalyticsOverview {
  total_knowledge_bases: number;
  total_documents: number;
  total_chunks: number;
  total_conversations: number;
  processing_documents: number;
  failed_documents: number;
  storage_used_bytes: number;
  recent_documents: DocumentItem[];
}

export interface AnalyticsUsage {
  total_queries: number;
  avg_retrieval_latency_ms: number;
  avg_reranking_latency_ms: number;
  avg_llm_latency_ms: number;
  avg_total_latency_ms: number;
  total_tokens_used: number;
  daily_usage: Array<{ date: string; queries: number; avg_latency_ms: number }>;
}

export interface UserSettings {
  user_id: string;
  email?: string;
  full_name?: string;
  preferred_model: string;
  llm_provider: string;
  temperature: number;
  max_output_tokens: number;
  retrieval_settings: {
    semantic_top_k: number;
    keyword_top_k: number;
    rrf_k: number;
    rerank_top_k: number;
    reranker_enabled: boolean;
    chunk_size: number;
    chunk_overlap: number;
  };
  updated_at: string;
}
