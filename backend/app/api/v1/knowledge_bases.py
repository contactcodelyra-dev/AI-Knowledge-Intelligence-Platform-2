from typing import List
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import case, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.security import AuthenticatedUser, get_current_user
from app.database.session import get_db
from app.models.entities import Document, KnowledgeBase
from app.schemas.schemas import KnowledgeBaseCreate, KnowledgeBaseResponse, KnowledgeBaseUpdate

router = APIRouter(prefix="/knowledge-bases", tags=["Knowledge Bases"])


async def _build_kb_response(db: AsyncSession, kb: KnowledgeBase) -> KnowledgeBaseResponse:
    stats = (
        await db.execute(
            select(
                func.count(Document.id),
                func.coalesce(func.sum(Document.file_size), 0),
                func.coalesce(func.sum(Document.chunk_count), 0),
                func.coalesce(func.sum(case((Document.status.in_(["uploaded", "processing"]), 1), else_=0)), 0),
                func.coalesce(func.sum(case((Document.status == "failed", 1), else_=0)), 0),
            ).where(Document.knowledge_base_id == kb.id)
        )
    ).one()

    processing_count = int(stats[3])
    failed_count = int(stats[4])
    idx_status = "processing" if processing_count > 0 else ("attention" if failed_count > 0 else "ready")

    return KnowledgeBaseResponse(
        id=kb.id,
        user_id=kb.user_id,
        name=kb.name,
        description=kb.description,
        embedding_model=kb.embedding_model,
        chunk_size=kb.chunk_size,
        chunk_overlap=kb.chunk_overlap,
        document_count=int(stats[0]),
        storage_bytes=int(stats[1]),
        total_chunks=int(stats[2]),
        indexing_status=idx_status,
        created_at=kb.created_at,
        updated_at=kb.updated_at,
    )


@router.post("", response_model=KnowledgeBaseResponse, status_code=status.HTTP_201_CREATED)
async def create_knowledge_base(
    payload: KnowledgeBaseCreate,
    user: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    if payload.chunk_overlap >= payload.chunk_size:
        raise HTTPException(status_code=400, detail="chunk_overlap must be smaller than chunk_size.")
    settings = get_settings()
    kb = KnowledgeBase(
        user_id=UUID(user.id),
        name=payload.name.strip(),
        description=payload.description.strip(),
        embedding_model=settings.EMBEDDING_MODEL,
        chunk_size=payload.chunk_size,
        chunk_overlap=payload.chunk_overlap,
    )
    db.add(kb)
    await db.commit()
    await db.refresh(kb)
    return await _build_kb_response(db, kb)


@router.get("", response_model=List[KnowledgeBaseResponse])
async def list_knowledge_bases(
    q: str | None = None,
    user: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    stmt = select(KnowledgeBase).where(KnowledgeBase.user_id == UUID(user.id))
    if q:
        stmt = stmt.where(KnowledgeBase.name.ilike(f"%{q.strip()}%"))
    stmt = stmt.order_by(KnowledgeBase.updated_at.desc())
    rows = (await db.execute(stmt)).scalars().all()
    return [await _build_kb_response(db, kb) for kb in rows]


@router.get("/{kb_id}", response_model=KnowledgeBaseResponse)
async def get_knowledge_base(
    kb_id: UUID,
    user: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    kb = (
        await db.execute(
            select(KnowledgeBase).where(KnowledgeBase.id == kb_id, KnowledgeBase.user_id == UUID(user.id))
        )
    ).scalar_one_or_none()
    if not kb:
        raise HTTPException(status_code=404, detail="Knowledge base not found.")
    return await _build_kb_response(db, kb)


@router.patch("/{kb_id}", response_model=KnowledgeBaseResponse)
async def update_knowledge_base(
    kb_id: UUID,
    payload: KnowledgeBaseUpdate,
    user: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    kb = (
        await db.execute(
            select(KnowledgeBase).where(KnowledgeBase.id == kb_id, KnowledgeBase.user_id == UUID(user.id))
        )
    ).scalar_one_or_none()
    if not kb:
        raise HTTPException(status_code=404, detail="Knowledge base not found.")

    if payload.name is not None:
        kb.name = payload.name.strip()
    if payload.description is not None:
        kb.description = payload.description.strip()
    if payload.chunk_size is not None:
        kb.chunk_size = payload.chunk_size
    if payload.chunk_overlap is not None:
        kb.chunk_overlap = payload.chunk_overlap
    if kb.chunk_overlap >= kb.chunk_size:
        raise HTTPException(status_code=400, detail="chunk_overlap must be smaller than chunk_size.")

    await db.commit()
    await db.refresh(kb)
    return await _build_kb_response(db, kb)


@router.delete("/{kb_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_knowledge_base(
    kb_id: UUID,
    user: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    kb = (
        await db.execute(
            select(KnowledgeBase).where(KnowledgeBase.id == kb_id, KnowledgeBase.user_id == UUID(user.id))
        )
    ).scalar_one_or_none()
    if not kb:
        raise HTTPException(status_code=404, detail="Knowledge base not found.")
    await db.delete(kb)
    await db.commit()
