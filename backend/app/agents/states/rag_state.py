from typing import Dict, List, Optional, TypedDict
from uuid import UUID

from app.retrieval.semantic.vector_search import RetrievedChunk
from app.schemas.schemas import Citation


class AgenticRAGState(TypedDict, total=False):
    user_id: UUID
    knowledge_base_id: UUID
    original_query: str
    rewritten_query: str
    query_intent: str
    conversation_history: List[Dict[str, str]]
    retrieved_chunks: List[RetrievedChunk]
    relevant_chunks: List[RetrievedChunk]
    is_relevant: bool
    retry_count: int
    max_retries: int
    context_text: str
    generated_answer: str
    is_grounded: bool
    citations: List[Citation]
    final_answer: str
    retrieval_latency_ms: float
    reranking_latency_ms: float
    llm_latency_ms: float
    reranker_enabled: bool
    llm_provider: Optional[str]
    llm_model: Optional[str]
    temperature: float
    max_output_tokens: int
    error: Optional[str]
    trace: List[str]
