from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.documents import _to_doc_response
from app.core.security import AuthenticatedUser, get_current_user
from app.database.session import get_db
from app.models.entities import Conversation, Document, DocumentChunk, KnowledgeBase, QueryAnalytics
from app.schemas.schemas import AnalyticsOverviewResponse, AnalyticsUsageResponse

router = APIRouter(prefix="/analytics", tags=["Analytics"])


@router.get("/overview", response_model=AnalyticsOverviewResponse)
async def get_overview(
    user: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    uid = UUID(user.id)
    kb_count = (await db.execute(select(func.count(KnowledgeBase.id)).where(KnowledgeBase.user_id == uid))).scalar_one()
    doc_count = (await db.execute(select(func.count(Document.id)).where(Document.user_id == uid))).scalar_one()
    chunk_count = (await db.execute(select(func.count(DocumentChunk.id)).where(DocumentChunk.user_id == uid))).scalar_one()
    conv_count = (await db.execute(select(func.count(Conversation.id)).where(Conversation.user_id == uid))).scalar_one()
    proc_count = (
        await db.execute(
            select(func.count(Document.id)).where(Document.user_id == uid, Document.status.in_(["uploaded", "processing"]))
        )
    ).scalar_one()
    failed_count = (
        await db.execute(select(func.count(Document.id)).where(Document.user_id == uid, Document.status == "failed"))
    ).scalar_one()
    storage_bytes = (
        await db.execute(select(func.coalesce(func.sum(Document.file_size), 0)).where(Document.user_id == uid))
    ).scalar_one()

    recent_docs = (
        await db.execute(select(Document).where(Document.user_id == uid).order_by(Document.created_at.desc()).limit(5))
    ).scalars().all()

    return AnalyticsOverviewResponse(
        total_knowledge_bases=int(kb_count),
        total_documents=int(doc_count),
        total_chunks=int(chunk_count),
        total_conversations=int(conv_count),
        processing_documents=int(proc_count),
        failed_documents=int(failed_count),
        storage_used_bytes=int(storage_bytes),
        recent_documents=[_to_doc_response(d) for d in recent_docs],
    )


@router.get("/usage", response_model=AnalyticsUsageResponse)
async def get_usage(
    user: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    uid = UUID(user.id)
    stats = (
        await db.execute(
            select(
                func.count(QueryAnalytics.id),
                func.coalesce(func.avg(QueryAnalytics.retrieval_latency_ms), 0.0),
                func.coalesce(func.avg(QueryAnalytics.reranking_latency_ms), 0.0),
                func.coalesce(func.avg(QueryAnalytics.llm_latency_ms), 0.0),
                func.coalesce(func.avg(QueryAnalytics.total_latency_ms), 0.0),
                func.coalesce(func.sum(QueryAnalytics.tokens_used), 0),
            ).where(QueryAnalytics.user_id == uid)
        )
    ).one()

    rows = (
        await db.execute(
            select(
                func.date_trunc("day", QueryAnalytics.created_at).label("day"),
                func.count(QueryAnalytics.id).label("queries"),
                func.avg(QueryAnalytics.total_latency_ms).label("avg_latency_ms"),
            )
            .where(QueryAnalytics.user_id == uid)
            .group_by("day")
            .order_by("day")
            .limit(30)
        )
    ).all()

    return AnalyticsUsageResponse(
        total_queries=int(stats[0]),
        avg_retrieval_latency_ms=round(float(stats[1]), 2),
        avg_reranking_latency_ms=round(float(stats[2]), 2),
        avg_llm_latency_ms=round(float(stats[3]), 2),
        avg_total_latency_ms=round(float(stats[4]), 2),
        total_tokens_used=int(stats[5]),
        daily_usage=[
            {
                "date": r.day.strftime("%Y-%m-%d") if r.day else "",
                "queries": int(r.queries),
                "avg_latency_ms": round(float(r.avg_latency_ms or 0.0), 2),
            }
            for r in rows
        ],
    )
