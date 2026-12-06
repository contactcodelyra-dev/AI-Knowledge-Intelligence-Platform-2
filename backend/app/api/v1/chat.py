import json
import time
from typing import List
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.workflows.agentic_rag import build_agentic_rag_graph
from app.core.config import get_settings
from app.core.security import AuthenticatedUser, get_current_user, rate_limiter
from app.database.session import get_db
from app.models.entities import Conversation, KnowledgeBase, Message, QueryAnalytics, UserSettings
from app.schemas.schemas import (
    ChatRequest,
    ChatResponse,
    Citation,
    ConversationResponse,
    ConversationUpdate,
    MessageResponse,
)

router = APIRouter(tags=["Chat & Conversations"])


def _to_message_response(m: Message) -> MessageResponse:
    return MessageResponse(
        id=m.id,
        conversation_id=m.conversation_id,
        role=m.role,
        content=m.content,
        citations=[Citation(**c) for c in (m.citations or [])],
        metadata=m.msg_metadata or {},
        created_at=m.created_at,
    )


@router.post("/chat", dependencies=[Depends(rate_limiter)])
async def chat_with_knowledge_base(
    payload: ChatRequest,
    user: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    user_uuid = UUID(user.id)
    kb = (
        await db.execute(
            select(KnowledgeBase).where(KnowledgeBase.id == payload.knowledge_base_id, KnowledgeBase.user_id == user_uuid)
        )
    ).scalar_one_or_none()
    if not kb:
        raise HTTPException(status_code=404, detail="Knowledge base not found.")

    # Load or create conversation
    conv: Conversation | None = None
    if payload.conversation_id:
        conv = (
            await db.execute(
                select(Conversation).where(
                    Conversation.id == payload.conversation_id,
                    Conversation.user_id == user_uuid,
                    Conversation.knowledge_base_id == kb.id,
                )
            )
        ).scalar_one_or_none()
        if not conv:
            raise HTTPException(status_code=404, detail="Conversation not found.")
    else:
        conv = Conversation(
            user_id=user_uuid,
            knowledge_base_id=kb.id,
            title=payload.query[:60] + ("..." if len(payload.query) > 60 else ""),
        )
        db.add(conv)
        await db.commit()
        await db.refresh(conv)

    # Fetch recent conversation history
    hist_rows = (
        await db.execute(
            select(Message)
            .where(Message.conversation_id == conv.id, Message.user_id == user_uuid)
            .order_by(Message.created_at.asc())
        )
    ).scalars().all()
    history = [{"role": m.role, "content": m.content} for m in hist_rows[-12:]]

    # Persist user message
    user_msg = Message(
        conversation_id=conv.id,
        user_id=user_uuid,
        role="user",
        content=payload.query,
    )
    db.add(user_msg)
    await db.commit()

    # Load user settings
    user_cfg = (
        await db.execute(select(UserSettings).where(UserSettings.user_id == user_uuid))
    ).scalar_one_or_none()
    settings = get_settings()
    reranker_enabled = (
        payload.rerank
        if payload.rerank is not None
        else (user_cfg.retrieval_settings.get("reranker_enabled", settings.RERANKER_ENABLED) if user_cfg else settings.RERANKER_ENABLED)
    )

    t_start = time.perf_counter()
    graph = build_agentic_rag_graph(db)
    result_state = await graph.ainvoke(
        {
            "user_id": user_uuid,
            "knowledge_base_id": kb.id,
            "original_query": payload.query,
            "conversation_history": history,
            "max_retries": settings.MAX_RETRIEVAL_RETRIES,
            "reranker_enabled": reranker_enabled,
            "llm_provider": user_cfg.llm_provider if user_cfg else settings.LLM_PROVIDER,
            "llm_model": user_cfg.preferred_model if user_cfg else settings.GEMINI_MODEL,
            "temperature": user_cfg.temperature if user_cfg else 0.2,
            "max_output_tokens": user_cfg.max_output_tokens if user_cfg else 2048,
        }
    )
    total_ms = (time.perf_counter() - t_start) * 1000

    final_answer = result_state.get("final_answer", "")
    citations_objs: List[Citation] = result_state.get("citations") or []
    citations_dicts = [c.model_dump() for c in citations_objs]

    trace_meta = {
        "trace": result_state.get("trace", []),
        "query_intent": result_state.get("query_intent"),
        "rewritten_query": result_state.get("rewritten_query"),
        "retry_count": result_state.get("retry_count", 0),
        "total_latency_ms": round(total_ms, 2),
        "retrieval_latency_ms": round(result_state.get("retrieval_latency_ms", 0.0), 2),
        "reranking_latency_ms": round(result_state.get("reranking_latency_ms", 0.0), 2),
        "llm_latency_ms": round(result_state.get("llm_latency_ms", 0.0), 2),
    }

    assistant_msg = Message(
        conversation_id=conv.id,
        user_id=user_uuid,
        role="assistant",
        content=final_answer,
        citations=citations_dicts,
        msg_metadata=trace_meta,
    )
    db.add(assistant_msg)

    # Record analytics
    analytics = QueryAnalytics(
        user_id=user_uuid,
        knowledge_base_id=kb.id,
        retrieval_latency_ms=result_state.get("retrieval_latency_ms", 0.0),
        reranking_latency_ms=result_state.get("reranking_latency_ms", 0.0),
        llm_latency_ms=result_state.get("llm_latency_ms", 0.0),
        total_latency_ms=total_ms,
        retrieved_count=len(result_state.get("retrieved_chunks") or []),
        reranked_count=len(result_state.get("relevant_chunks") or []),
        retry_count=result_state.get("retry_count", 0),
    )
    db.add(analytics)
    await db.commit()
    await db.refresh(assistant_msg)

    if payload.stream:
        async def event_stream():
            words = final_answer.split(" ")
            for i in range(0, len(words), 4):
                chunk_text = " ".join(words[i : i + 4]) + (" " if i + 4 < len(words) else "")
                yield f"data: {json.dumps({'type': 'token', 'content': chunk_text})}\n\n"
            yield f"data: {json.dumps({'type': 'done', 'conversation_id': str(conv.id), 'message': _to_message_response(assistant_msg).model_dump(mode='json'), 'workflow_trace': trace_meta})}\n\n"

        return StreamingResponse(event_stream(), media_type="text/event-stream")

    return ChatResponse(
        conversation_id=conv.id,
        message=_to_message_response(assistant_msg),
        workflow_trace=trace_meta,
    )


@router.get("/conversations", response_model=List[ConversationResponse])
async def list_conversations(
    knowledge_base_id: UUID | None = None,
    user: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    stmt = select(Conversation).where(Conversation.user_id == UUID(user.id))
    if knowledge_base_id:
        stmt = stmt.where(Conversation.knowledge_base_id == knowledge_base_id)
    stmt = stmt.order_by(Conversation.updated_at.desc())
    convs = (await db.execute(stmt)).scalars().all()
    return [
        ConversationResponse(
            id=c.id,
            user_id=c.user_id,
            knowledge_base_id=c.knowledge_base_id,
            title=c.title,
            created_at=c.created_at,
            updated_at=c.updated_at,
            messages=[],
        )
        for c in convs
    ]


@router.get("/conversations/{conv_id}", response_model=ConversationResponse)
async def get_conversation(
    conv_id: UUID,
    user: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    user_uuid = UUID(user.id)
    conv = (
        await db.execute(select(Conversation).where(Conversation.id == conv_id, Conversation.user_id == user_uuid))
    ).scalar_one_or_none()
    if not conv:
        raise HTTPException(status_code=404, detail="Conversation not found.")
    msgs = (
        await db.execute(
            select(Message)
            .where(Message.conversation_id == conv.id, Message.user_id == user_uuid)
            .order_by(Message.created_at.asc())
        )
    ).scalars().all()
    return ConversationResponse(
        id=conv.id,
        user_id=conv.user_id,
        knowledge_base_id=conv.knowledge_base_id,
        title=conv.title,
        created_at=conv.created_at,
        updated_at=conv.updated_at,
        messages=[_to_message_response(m) for m in msgs],
    )


@router.patch("/conversations/{conv_id}", response_model=ConversationResponse)
async def rename_conversation(
    conv_id: UUID,
    payload: ConversationUpdate,
    user: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    conv = (
        await db.execute(select(Conversation).where(Conversation.id == conv_id, Conversation.user_id == UUID(user.id)))
    ).scalar_one_or_none()
    if not conv:
        raise HTTPException(status_code=404, detail="Conversation not found.")
    conv.title = payload.title.strip()
    await db.commit()
    await db.refresh(conv)
    return ConversationResponse(
        id=conv.id,
        user_id=conv.user_id,
        knowledge_base_id=conv.knowledge_base_id,
        title=conv.title,
        created_at=conv.created_at,
        updated_at=conv.updated_at,
        messages=[],
    )


@router.delete("/conversations/{conv_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_conversation(
    conv_id: UUID,
    user: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    conv = (
        await db.execute(select(Conversation).where(Conversation.id == conv_id, Conversation.user_id == UUID(user.id)))
    ).scalar_one_or_none()
    if not conv:
        raise HTTPException(status_code=404, detail="Conversation not found.")
    await db.delete(conv)
    await db.commit()
