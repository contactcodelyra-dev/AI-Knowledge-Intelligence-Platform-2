from typing import List
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.retrieval.semantic.vector_search import RetrievedChunk


async def keyword_search(
    db: AsyncSession,
    query: str,
    knowledge_base_id: UUID,
    user_id: UUID,
    top_k: int = 20,
) -> List[RetrievedChunk]:
    """
    Perform keyword search using PostgreSQL Full-Text Search (tsvector + websearch_to_tsquery + ts_rank_cd).
    Note: This is PostgreSQL FTS ranking, not BM25.
    """
    if not query.strip():
        return []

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
            ts_rank_cd(dc.fts_vector, websearch_to_tsquery('english', :query_text)) AS rank
        FROM public.document_chunks dc
        JOIN public.documents d ON d.id = dc.document_id
        WHERE dc.knowledge_base_id = CAST(:kb_id AS uuid)
          AND dc.user_id = CAST(:user_id AS uuid)
          AND d.status = 'indexed'
          AND dc.fts_vector @@ websearch_to_tsquery('english', :query_text)
        ORDER BY rank DESC
        LIMIT :top_k
        """
    )

    result = await db.execute(
        sql,
        {
            "query_text": query,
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
            keyword_score=float(row["rank"]) if row["rank"] is not None else 0.0,
        )
        for row in rows
    ]
