import hashlib
import time
import uuid
from typing import Optional
from uuid import UUID

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.logging import get_logger
from app.database.session import AsyncSessionLocal
from app.database.supabase_client import get_supabase_admin_client
from app.ingestion.chunkers.text_chunker import DocumentChunker
from app.ingestion.cleaners.text_cleaner import clean_text
from app.ingestion.embeddings.embedding_service import get_embedding_service
from app.ingestion.parsers.document_parser import (
    ParsedDocument,
    fetch_and_parse_url,
    parse_document_bytes,
    validate_file_format,
)
from app.models.entities import Document, DocumentChunk, KnowledgeBase

logger = get_logger(__name__)


def compute_sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


async def upload_to_supabase_storage(storage_path: str, data: bytes, mime_type: Optional[str]) -> None:
    """Upload raw file bytes to Supabase Storage if configured."""
    settings = get_settings()
    try:
        client = get_supabase_admin_client()
        if not client:
            logger.warning("Supabase client not configured; skipping remote storage upload.")
            return
        client.storage.from_(settings.SUPABASE_STORAGE_BUCKET).upload(
            path=storage_path,
            file=data,
            file_options={"content-type": mime_type or "application/octet-stream", "upsert": "true"},
        )
    except Exception as exc:
        logger.warning(
            "Supabase Storage upload failed; continuing with in-memory ingestion",
            extra={"extra_data": {"storage_path": storage_path, "error": str(exc)}},
        )


async def delete_from_supabase_storage(storage_path: Optional[str]) -> None:
    if not storage_path:
        return
    settings = get_settings()
    try:
        client = get_supabase_admin_client()
        if not client:
            return
        client.storage.from_(settings.SUPABASE_STORAGE_BUCKET).remove([storage_path])
    except Exception as exc:
        logger.warning("Failed to delete storage object", extra={"extra_data": {"error": str(exc)}})


async def download_from_supabase_storage(storage_path: str) -> bytes:
    client = get_supabase_admin_client()
    if not client:
        raise RuntimeError("Supabase Storage is not configured.")
    settings = get_settings()
    return client.storage.from_(settings.SUPABASE_STORAGE_BUCKET).download(storage_path)


async def process_document_pipeline(
    document_id: UUID,
    raw_bytes: Optional[bytes] = None,
    raw_text: Optional[str] = None,
    source_url: Optional[str] = None,
) -> None:
    """
    Background worker pipeline:
    Parse -> Clean -> Chunk -> Embed -> Store in PostgreSQL + pgvector.
    """
    start_time = time.perf_counter()
    settings = get_settings()

    async with AsyncSessionLocal() as db:
        result = await db.execute(select(Document).where(Document.id == document_id))
        doc = result.scalar_one_or_none()
        if not doc:
            return

        kb_res = await db.execute(select(KnowledgeBase).where(KnowledgeBase.id == doc.knowledge_base_id))
        kb = kb_res.scalar_one_or_none()
        chunk_size = kb.chunk_size if kb else settings.DEFAULT_CHUNK_SIZE
        chunk_overlap = kb.chunk_overlap if kb else settings.DEFAULT_CHUNK_OVERLAP

        try:
            doc.status = "processing"
            doc.processing_progress = 15
            doc.processing_error = None
            await db.commit()

            # 1. Obtain parsed document
            parsed: ParsedDocument
            if source_url:
                parsed = await fetch_and_parse_url(source_url)
            elif raw_text is not None:
                from app.ingestion.parsers.document_parser import ParsedSegment
                parsed = ParsedDocument(segments=[ParsedSegment(text=raw_text)])
            else:
                file_bytes = raw_bytes
                if file_bytes is None and doc.storage_path:
                    file_bytes = await download_from_supabase_storage(doc.storage_path)
                if file_bytes is None:
                    raise ValueError("No document bytes available for processing.")
                parsed = parse_document_bytes(file_bytes, doc.file_type)

            doc.processing_progress = 40
            await db.commit()

            # 2. Clean text segments
            cleaned_segments = []
            for seg in parsed.segments:
                cleaned = clean_text(seg.text)
                if cleaned:
                    cleaned_segments.append(
                        {
                            "text": cleaned,
                            "page_number": seg.page_number,
                            "source_url": source_url or doc.source_url,
                            "metadata": seg.metadata,
                        }
                    )

            if not cleaned_segments:
                raise ValueError("No extractable text found in document.")

            # 3. Chunking
            chunker = DocumentChunker(chunk_size=chunk_size, chunk_overlap=chunk_overlap)
            chunks = chunker.chunk_segments(
                cleaned_segments,
                base_metadata={"filename": doc.filename, "file_type": doc.file_type},
            )
            if not chunks:
                raise ValueError("Document produced zero chunks after splitting.")

            doc.processing_progress = 65
            await db.commit()

            # 4. Generate embeddings
            embed_start = time.perf_counter()
            embedding_service = get_embedding_service()
            embeddings = await embedding_service.aembed_texts([c.content for c in chunks])
            embed_ms = (time.perf_counter() - embed_start) * 1000

            doc.processing_progress = 85
            await db.commit()

            # 5. Remove old chunks (in case of reindex) and insert new chunks
            await db.execute(delete(DocumentChunk).where(DocumentChunk.document_id == doc.id))

            db_chunks = [
                DocumentChunk(
                    document_id=doc.id,
                    knowledge_base_id=doc.knowledge_base_id,
                    user_id=doc.user_id,
                    content=chunk.content,
                    chunk_index=chunk.chunk_index,
                    page_number=chunk.page_number,
                    source_url=chunk.source_url,
                    chunk_metadata=chunk.metadata,
                    embedding=emb,
                    embedding_model=embedding_service.model_name,
                )
                for chunk, emb in zip(chunks, embeddings)
            ]
            db.add_all(db_chunks)

            total_ms = (time.perf_counter() - start_time) * 1000
            doc.status = "indexed"
            doc.processing_progress = 100
            doc.chunk_count = len(db_chunks)
            doc.doc_metadata = {
                **(doc.doc_metadata or {}),
                **parsed.metadata,
                "ingestion_duration_ms": round(total_ms, 2),
                "embedding_duration_ms": round(embed_ms, 2),
            }
            await db.commit()
            logger.info(
                "Document indexed successfully",
                extra={"extra_data": {"document_id": str(doc.id), "chunks": len(db_chunks), "duration_ms": round(total_ms, 2)}},
            )

        except Exception as exc:
            logger.error("Document ingestion failed", extra={"extra_data": {"document_id": str(doc.id), "error": str(exc)}})
            doc.status = "failed"
            doc.processing_error = str(exc)
            doc.processing_progress = 0
            await db.commit()


async def create_document_record(
    db: AsyncSession,
    user_id: UUID,
    knowledge_base_id: UUID,
    filename: str,
    file_type: str,
    mime_type: Optional[str],
    file_size: int,
    content_hash: str,
    storage_path: Optional[str] = None,
    source_url: Optional[str] = None,
) -> Document:
    """Create a document record after checking for duplicates in the same knowledge base."""
    dup_stmt = select(Document).where(
        Document.knowledge_base_id == knowledge_base_id,
        Document.user_id == user_id,
        Document.content_hash == content_hash,
        Document.status != "deleting",
    )
    existing = (await db.execute(dup_stmt)).scalar_one_or_none()
    if existing:
        if existing.status == "failed":
            await db.delete(existing)
            await db.commit()
        else:
            raise ValueError(f"Duplicate document detected: '{existing.filename}' already exists in this knowledge base.")

    doc = Document(
        id=uuid.uuid4(),
        knowledge_base_id=knowledge_base_id,
        user_id=user_id,
        filename=filename,
        file_type=file_type,
        mime_type=mime_type,
        file_size=file_size,
        storage_path=storage_path,
        source_url=source_url,
        content_hash=content_hash,
        status="uploaded",
        processing_progress=5,
    )
    db.add(doc)
    await db.commit()
    await db.refresh(doc)
    return doc


def validate_upload_constraints(filename: str, mime_type: Optional[str], file_size: int) -> str:
    settings = get_settings()
    if file_size > settings.max_upload_bytes:
        raise ValueError(f"File size exceeds maximum limit of {settings.MAX_UPLOAD_SIZE_MB} MB.")
    if file_size == 0:
        raise ValueError("Uploaded file is empty.")
    return validate_file_format(filename, mime_type)
