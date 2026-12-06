from typing import List
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, File, HTTPException, UploadFile, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import AuthenticatedUser, get_current_user, validate_url_ssrf
from app.database.session import get_db
from app.models.entities import Document, KnowledgeBase
from app.schemas.schemas import DocumentResponse, TextIngestRequest, URLIngestRequest
from app.services.ingestion_service import (
    compute_sha256,
    create_document_record,
    delete_from_supabase_storage,
    process_document_pipeline,
    upload_to_supabase_storage,
    validate_upload_constraints,
)

router = APIRouter(tags=["Documents"])


def _to_doc_response(doc: Document) -> DocumentResponse:
    return DocumentResponse(
        id=doc.id,
        knowledge_base_id=doc.knowledge_base_id,
        user_id=doc.user_id,
        filename=doc.filename,
        file_type=doc.file_type,
        mime_type=doc.mime_type,
        file_size=doc.file_size,
        storage_path=doc.storage_path,
        source_url=doc.source_url,
        status=doc.status,
        processing_progress=doc.processing_progress,
        processing_error=doc.processing_error,
        chunk_count=doc.chunk_count,
        metadata=doc.doc_metadata or {},
        created_at=doc.created_at,
        updated_at=doc.updated_at,
    )


async def _verify_kb_owner(db: AsyncSession, kb_id: UUID, user_id: UUID) -> KnowledgeBase:
    kb = (
        await db.execute(select(KnowledgeBase).where(KnowledgeBase.id == kb_id, KnowledgeBase.user_id == user_id))
    ).scalar_one_or_none()
    if not kb:
        raise HTTPException(status_code=404, detail="Knowledge base not found.")
    return kb


@router.post("/knowledge-bases/{kb_id}/documents", response_model=List[DocumentResponse], status_code=status.HTTP_202_ACCEPTED)
async def upload_documents(
    kb_id: UUID,
    background_tasks: BackgroundTasks,
    files: List[UploadFile] = File(...),
    user: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    user_uuid = UUID(user.id)
    await _verify_kb_owner(db, kb_id, user_uuid)

    created_docs: List[DocumentResponse] = []
    for file in files:
        raw_bytes = await file.read()
        try:
            ext = validate_upload_constraints(file.filename or "untitled", file.content_type, len(raw_bytes))
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))

        content_hash = compute_sha256(raw_bytes)
        safe_filename = (file.filename or "untitled").replace(" ", "_")
        storage_path = f"{user.id}/{kb_id}/{content_hash}_{safe_filename}"

        try:
            doc = await create_document_record(
                db=db,
                user_id=user_uuid,
                knowledge_base_id=kb_id,
                filename=file.filename or "untitled",
                file_type=ext,
                mime_type=file.content_type,
                file_size=len(raw_bytes),
                content_hash=content_hash,
                storage_path=storage_path,
            )
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc))

        await upload_to_supabase_storage(storage_path, raw_bytes, file.content_type)
        background_tasks.add_task(process_document_pipeline, doc.id, raw_bytes=raw_bytes)
        created_docs.append(_to_doc_response(doc))

    return created_docs


@router.post("/knowledge-bases/{kb_id}/urls", response_model=DocumentResponse, status_code=status.HTTP_202_ACCEPTED)
async def ingest_url(
    kb_id: UUID,
    payload: URLIngestRequest,
    background_tasks: BackgroundTasks,
    user: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    user_uuid = UUID(user.id)
    await _verify_kb_owner(db, kb_id, user_uuid)

    try:
        safe_url = validate_url_ssrf(payload.url)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=f"URL rejected by security policy: {exc}")

    url_hash = compute_sha256(safe_url.encode("utf-8"))
    try:
        doc = await create_document_record(
            db=db,
            user_id=user_uuid,
            knowledge_base_id=kb_id,
            filename=payload.title or safe_url,
            file_type=".html",
            mime_type="text/html",
            file_size=len(safe_url.encode("utf-8")),
            content_hash=url_hash,
            source_url=safe_url,
        )
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc))

    background_tasks.add_task(process_document_pipeline, doc.id, source_url=safe_url)
    return _to_doc_response(doc)


@router.post("/knowledge-bases/{kb_id}/text", response_model=DocumentResponse, status_code=status.HTTP_202_ACCEPTED)
async def ingest_plain_text(
    kb_id: UUID,
    payload: TextIngestRequest,
    background_tasks: BackgroundTasks,
    user: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    user_uuid = UUID(user.id)
    await _verify_kb_owner(db, kb_id, user_uuid)

    raw_bytes = payload.content.encode("utf-8")
    text_hash = compute_sha256(raw_bytes)

    try:
        doc = await create_document_record(
            db=db,
            user_id=user_uuid,
            knowledge_base_id=kb_id,
            filename=f"{payload.title}.txt",
            file_type=".txt",
            mime_type="text/plain",
            file_size=len(raw_bytes),
            content_hash=text_hash,
        )
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc))

    background_tasks.add_task(process_document_pipeline, doc.id, raw_text=payload.content)
    return _to_doc_response(doc)


@router.get("/knowledge-bases/{kb_id}/documents", response_model=List[DocumentResponse])
async def list_kb_documents(
    kb_id: UUID,
    user: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    user_uuid = UUID(user.id)
    await _verify_kb_owner(db, kb_id, user_uuid)
    rows = (
        await db.execute(
            select(Document)
            .where(Document.knowledge_base_id == kb_id, Document.user_id == user_uuid)
            .order_by(Document.created_at.desc())
        )
    ).scalars().all()
    return [_to_doc_response(d) for d in rows]


@router.get("/documents/{doc_id}", response_model=DocumentResponse)
async def get_document(
    doc_id: UUID,
    user: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    doc = (
        await db.execute(select(Document).where(Document.id == doc_id, Document.user_id == UUID(user.id)))
    ).scalar_one_or_none()
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found.")
    return _to_doc_response(doc)


@router.post("/documents/{doc_id}/retry", response_model=DocumentResponse, status_code=status.HTTP_202_ACCEPTED)
async def retry_document(
    doc_id: UUID,
    background_tasks: BackgroundTasks,
    user: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    doc = (
        await db.execute(select(Document).where(Document.id == doc_id, Document.user_id == UUID(user.id)))
    ).scalar_one_or_none()
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found.")
    doc.status = "uploaded"
    doc.processing_error = None
    doc.processing_progress = 10
    await db.commit()
    await db.refresh(doc)
    background_tasks.add_task(process_document_pipeline, doc.id, source_url=doc.source_url)
    return _to_doc_response(doc)


@router.post("/documents/{doc_id}/reindex", response_model=DocumentResponse, status_code=status.HTTP_202_ACCEPTED)
async def reindex_document(
    doc_id: UUID,
    background_tasks: BackgroundTasks,
    user: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    doc = (
        await db.execute(select(Document).where(Document.id == doc_id, Document.user_id == UUID(user.id)))
    ).scalar_one_or_none()
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found.")
    doc.status = "uploaded"
    doc.processing_progress = 10
    await db.commit()
    await db.refresh(doc)
    background_tasks.add_task(process_document_pipeline, doc.id, source_url=doc.source_url)
    return _to_doc_response(doc)


@router.delete("/documents/{doc_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_document(
    doc_id: UUID,
    user: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    doc = (
        await db.execute(select(Document).where(Document.id == doc_id, Document.user_id == UUID(user.id)))
    ).scalar_one_or_none()
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found.")
    storage_path = doc.storage_path
    await db.delete(doc)
    await db.commit()
    await delete_from_supabase_storage(storage_path)
