from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.ingestion.embeddings.embedding_service import get_embedding_service


@dataclass
class RetrievedChunk:
    chunk_id: str
    document_id: str
    knowledge_base_id: str
    filename: str
    content: str
    chunk_index: int
    page_number: Optional[int] = None
    source_url: Optional[str] = None
    metadata: Dict[str, Any] = field(default_factory=dict)
    semantic_score: Optional[float] = None
    keyword_score: Optional[float] = None
    rrf_score: Optional[float] = None
    rerank_score: Optional[float] = None


async def semantic_search(
    db: AsyncSession,
    query: str,
    knowledge_base_id: UUID,
    user_id: UUID,
    top_k: int = 20,
) -> List[RetrievedChunk]:
    """Perform semantic cosine-similarity search using Supabase pgvector."""
    embedding_service = get_embedding_service()
    query_vec = await embedding_service.aembed_query(query)
    vec_literal = "[" + ",".join(f"{v:.8f}" for v in query_vec) + "]"

    sql = text(
        """
        SELECT
            dc.id::text AS chunk_id,
            dc.document_id::text AS document_id,
            dc.knowledge_base_id::text AS knowledge_base_id,
            d.filename AS filename,
            dc.content AS content,
            dc.chunk_index AS chunk_index,
            dc.page_number AS page_number,
            dc.source_url AS source_url,
            dc.metadata AS metadata,
            1 - (dc.embedding <=> CAST(:query_vec AS vector)) AS similarity
        FROM public.document_chunks dc
        JOIN public.documents d ON d.id = dc.document_id
        WHERE dc.knowledge_base_id = CAST(:kb_id AS uuid)
          AND dc.user_id = CAST(:user_id AS uuid)
          AND d.status = 'indexed'
          AND dc.embedding IS NOT NULL
        ORDER BY dc.embedding <=> CAST(:query_vec AS vector)
        LIMIT :top_k
        """
    )

    result = await db.execute(
        sql,
        {
            "query_vec": vec_literal,
            "kb_id": str(knowledge_base_id),
            "user_id": str(user_id),
            "top_k": top_k,
        },
    )
    rows = result.mappings().all()
    return [
        RetrievedChunk(
            chunk_id=row["chunk_id"],
            document_id=row["document_id"],
            knowledge_base_id=row["knowledge_base_id"],
            filename=row["filename"],
            content=row["content"],
            chunk_index=row["chunk_index"],
            page_number=row["page_number"],
            source_url=row["source_url"],
            metadata=row["metadata"] or {},
            semantic_score=float(row["similarity"]) if row["similarity"] is not None else 0.0,
        )
        for row in rows
    ]
