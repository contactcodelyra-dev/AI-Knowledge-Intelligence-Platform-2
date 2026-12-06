from datetime import datetime
from typing import Any, Dict, List, Optional
from uuid import UUID

from pydantic import BaseModel, Field


# --- Knowledge Base ---
class KnowledgeBaseCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)
    description: str = Field(default="", max_length=1000)
    chunk_size: int = Field(default=700, ge=100, le=4000)
    chunk_overlap: int = Field(default=100, ge=0, le=1000)


class KnowledgeBaseUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=120)
    description: Optional[str] = Field(default=None, max_length=1000)
    chunk_size: Optional[int] = Field(default=None, ge=100, le=4000)
    chunk_overlap: Optional[int] = Field(default=None, ge=0, le=1000)


class KnowledgeBaseResponse(BaseModel):
    id: UUID
    user_id: UUID
    name: str
    description: Optional[str] = ""
    embedding_model: str
    chunk_size: int
    chunk_overlap: int
    document_count: int = 0
    total_chunks: int = 0
    storage_bytes: int = 0
    indexing_status: str = "ready"
    created_at: datetime
    updated_at: datetime


# --- Documents ---
class DocumentResponse(BaseModel):
    id: UUID
    knowledge_base_id: UUID
    user_id: UUID
    filename: str
    file_type: str
    mime_type: Optional[str] = None
    file_size: int
    storage_path: Optional[str] = None
    source_url: Optional[str] = None
    status: str
    processing_progress: int
    processing_error: Optional[str] = None
    chunk_count: int
    metadata: Dict[str, Any] = Field(default_factory=dict)
    created_at: datetime
    updated_at: datetime


class URLIngestRequest(BaseModel):
    url: str = Field(..., min_length=8, max_length=2048)
    title: Optional[str] = Field(default=None, max_length=200)


class TextIngestRequest(BaseModel):
    title: str = Field(..., min_length=1, max_length=200)
    content: str = Field(..., min_length=10, max_length=500000)


# --- Chat & Citations ---
class Citation(BaseModel):
    document_id: str
    document_name: str
    knowledge_base_id: str
    chunk_id: str
    page_number: Optional[int] = None
    source_url: Optional[str] = None
    relevant_text: str
    score: Optional[float] = None


class ChatRequest(BaseModel):
    knowledge_base_id: UUID
    conversation_id: Optional[UUID] = None
    query: str = Field(..., min_length=1, max_length=4000)
    stream: bool = False
    rerank: Optional[bool] = None


class MessageResponse(BaseModel):
    id: UUID
    conversation_id: UUID
    role: str
    content: str
    citations: List[Citation] = Field(default_factory=list)
    metadata: Dict[str, Any] = Field(default_factory=dict)
    created_at: datetime


class ConversationResponse(BaseModel):
    id: UUID
    user_id: UUID
    knowledge_base_id: UUID
    title: str
    created_at: datetime
    updated_at: datetime
    messages: List[MessageResponse] = Field(default_factory=list)


class ConversationUpdate(BaseModel):
    title: str = Field(..., min_length=1, max_length=200)


class ChatResponse(BaseModel):
    conversation_id: UUID
    message: MessageResponse
    workflow_trace: Dict[str, Any] = Field(default_factory=dict)


# --- Evaluation ---
class EvalItem(BaseModel):
    question: str
    ground_truth: str
    reference_contexts: List[str] = Field(default_factory=list)


class EvaluationDatasetCreate(BaseModel):
    knowledge_base_id: UUID
    name: str = Field(..., min_length=1, max_length=150)
    description: str = Field(default="", max_length=500)
    items: List[EvalItem] = Field(..., min_length=1)


class EvaluationDatasetResponse(BaseModel):
    id: UUID
    user_id: UUID
    knowledge_base_id: UUID
    name: str
    description: Optional[str] = ""
    items: List[Dict[str, Any]]
    created_at: datetime


class EvaluationRunCreate(BaseModel):
    dataset_id: UUID
    modes: List[str] = Field(default_factory=lambda: ["agentic_rag"])


class EvaluationRunResponse(BaseModel):
    id: UUID
    user_id: UUID
    dataset_id: UUID
    mode: str
    status: str
    metrics: Dict[str, Any] = Field(default_factory=dict)
    results: List[Dict[str, Any]] = Field(default_factory=list)
    configuration: Dict[str, Any] = Field(default_factory=dict)
    error_message: Optional[str] = None
    created_at: datetime
    completed_at: Optional[datetime] = None


# --- Settings & Profile ---
class RetrievalSettings(BaseModel):
    semantic_top_k: int = Field(default=20, ge=1, le=100)
    keyword_top_k: int = Field(default=20, ge=1, le=100)
    rrf_k: int = Field(default=60, ge=1, le=200)
    rerank_top_k: int = Field(default=5, ge=1, le=25)
    reranker_enabled: bool = True
    chunk_size: int = Field(default=700, ge=100, le=4000)
    chunk_overlap: int = Field(default=100, ge=0, le=1000)


class UserSettingsUpdate(BaseModel):
    preferred_model: Optional[str] = None
    llm_provider: Optional[str] = None
    temperature: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    max_output_tokens: Optional[int] = Field(default=None, ge=128, le=8192)
    retrieval_settings: Optional[RetrievalSettings] = None
    full_name: Optional[str] = None


class UserSettingsResponse(BaseModel):
    user_id: UUID
    email: Optional[str] = None
    full_name: Optional[str] = None
    preferred_model: str
    llm_provider: str
    temperature: float
    max_output_tokens: int
    retrieval_settings: Dict[str, Any]
    updated_at: datetime


# --- Analytics ---
class AnalyticsOverviewResponse(BaseModel):
    total_knowledge_bases: int
    total_documents: int
    total_chunks: int
    total_conversations: int
    processing_documents: int
    failed_documents: int
    storage_used_bytes: int
    recent_documents: List[DocumentResponse] = Field(default_factory=list)


class AnalyticsUsageResponse(BaseModel):
    total_queries: int
    avg_retrieval_latency_ms: float
    avg_reranking_latency_ms: float
    avg_llm_latency_ms: float
    avg_total_latency_ms: float
    total_tokens_used: int
    daily_usage: List[Dict[str, Any]] = Field(default_factory=list)
