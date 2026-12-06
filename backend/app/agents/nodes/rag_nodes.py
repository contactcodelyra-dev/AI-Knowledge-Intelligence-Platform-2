import time
from typing import Any, Dict

from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.states.rag_state import AgenticRAGState
from app.core.logging import get_logger
from app.rag.citations.citation_extractor import extract_and_validate_citations
from app.rag.context.context_builder import build_context_string, format_conversation_history
from app.rag.generation.llm_provider import get_llm
from app.rag.prompts.templates import (
    GROUNDING_CHECK_PROMPT,
    QUERY_REWRITE_PROMPT,
    RAG_ANSWER_PROMPT,
    RELEVANCE_GRADER_PROMPT,
)
from app.retrieval.hybrid.hybrid_retriever import hybrid_retrieve

logger = get_logger(__name__)

INSUFFICIENT_INFO_MSG = (
    "The selected knowledge base does not contain sufficient information to answer this question."
)


class RAGWorkflowNodes:
    """Implements the 9 LangGraph nodes for the Agentic RAG workflow."""

    def __init__(self, db: AsyncSession):
        self.db = db

    def _append_trace(self, state: AgenticRAGState, node_name: str) -> list[str]:
        return [*(state.get("trace") or []), node_name]

    async def query_analyzer(self, state: AgenticRAGState) -> Dict[str, Any]:
        try:
            q = (state.get("original_query") or "").strip()
            intent = "factual"
            if any(w in q.lower() for w in ["compare", "difference", "versus", "vs"]):
                intent = "comparative"
            elif any(w in q.lower() for w in ["summarize", "overview", "summary"]):
                intent = "summarization"
            return {
                "query_intent": intent,
                "rewritten_query": q,
                "retry_count": state.get("retry_count", 0),
                "trace": self._append_trace(state, "query_analyzer"),
            }
        except Exception as exc:
            logger.error("query_analyzer failed", extra={"extra_data": {"error": str(exc)}})
            return {"error": str(exc), "trace": self._append_trace(state, "query_analyzer:error")}

    async def query_rewriter(self, state: AgenticRAGState) -> Dict[str, Any]:
        trace = self._append_trace(state, "query_rewriter")
        is_retry = "hybrid_retriever" in (state.get("trace") or [])
        next_retry_count = state.get("retry_count", 0) + (1 if is_retry else 0)
        try:
            history = format_conversation_history(state.get("conversation_history") or [])
            original = state.get("original_query", "")
            # On first pass without history, skip extra LLM call to reduce latency
            if history == "None" and not is_retry:
                return {"rewritten_query": original, "retry_count": next_retry_count, "trace": trace}

            llm = get_llm(
                provider=state.get("llm_provider"),
                model_name=state.get("llm_model"),
                temperature=0.0,
                max_output_tokens=128,
            )
            prompt = QUERY_REWRITE_PROMPT.format_messages(history=history, question=original)
            resp = await llm.ainvoke(prompt)
            rewritten = str(resp.content).strip() or original
            return {
                "rewritten_query": rewritten,
                "retry_count": next_retry_count,
                "trace": trace,
            }
        except Exception as exc:
            logger.warning("query_rewriter fallback to original", extra={"extra_data": {"error": str(exc)}})
            return {
                "rewritten_query": state.get("original_query", ""),
                "retry_count": next_retry_count,
                "trace": trace,
            }

    async def hybrid_retriever(self, state: AgenticRAGState) -> Dict[str, Any]:
        trace = self._append_trace(state, "hybrid_retriever")
        try:
            query = state.get("rewritten_query") or state.get("original_query", "")
            result = await hybrid_retrieve(
                db=self.db,
                query=query,
                knowledge_base_id=state["knowledge_base_id"],
                user_id=state["user_id"],
                reranker_enabled=state.get("reranker_enabled"),
                mode="hybrid_rerank",
            )
            return {
                "retrieved_chunks": result.chunks,
                "retrieval_latency_ms": state.get("retrieval_latency_ms", 0.0) + result.retrieval_latency_ms,
                "reranking_latency_ms": state.get("reranking_latency_ms", 0.0) + result.reranking_latency_ms,
                "trace": trace,
            }
        except Exception as exc:
            logger.error("hybrid_retriever failed", extra={"extra_data": {"error": str(exc)}})
            return {"retrieved_chunks": [], "error": str(exc), "trace": trace}

    async def document_relevance_grader(self, state: AgenticRAGState) -> Dict[str, Any]:
        trace = self._append_trace(state, "document_relevance_grader")
        chunks = state.get("retrieved_chunks") or []
        if not chunks:
            return {"is_relevant": False, "relevant_chunks": [], "trace": trace}

        try:
            llm = get_llm(
                provider=state.get("llm_provider"),
                model_name=state.get("llm_model"),
                temperature=0.0,
                max_output_tokens=16,
            )
            preview_ctx = build_context_string(chunks[:5], max_chars=4000)
            prompt = RELEVANCE_GRADER_PROMPT.format_messages(
                question=state.get("original_query", ""),
                context=preview_ctx,
            )
            resp = await llm.ainvoke(prompt)
            verdict = str(resp.content).strip().upper()
            is_rel = "RELEVANT" in verdict and "IRRELEVANT" not in verdict
            max_retries = state.get("max_retries", 2)
            # If retries are exhausted and we still have retrieved chunks, let answer_generator inspect them
            if not is_rel and state.get("retry_count", 0) >= max_retries and chunks:
                return {"is_relevant": True, "relevant_chunks": chunks, "trace": trace}
            return {
                "is_relevant": is_rel,
                "relevant_chunks": chunks if is_rel else [],
                "trace": trace,
            }
        except Exception as exc:
            logger.warning("document_relevance_grader fallback", extra={"extra_data": {"error": str(exc)}})
            # Fallback to chunks if LLM grading fails (e.g. quota/rate limit)
            return {"is_relevant": len(chunks) > 0, "relevant_chunks": chunks, "trace": trace}

    async def context_builder(self, state: AgenticRAGState) -> Dict[str, Any]:
        trace = self._append_trace(state, "context_builder")
        chunks = state.get("relevant_chunks") or []
        ctx = build_context_string(chunks)
        return {"context_text": ctx, "trace": trace}

    async def answer_generator(self, state: AgenticRAGState) -> Dict[str, Any]:
        trace = self._append_trace(state, "answer_generator")
        if not state.get("context_text"):
            return {"generated_answer": INSUFFICIENT_INFO_MSG, "trace": trace}

        t0 = time.perf_counter()
        try:
            llm = get_llm(
                provider=state.get("llm_provider"),
                model_name=state.get("llm_model"),
                temperature=state.get("temperature", 0.2),
                max_output_tokens=state.get("max_output_tokens", 2048),
            )
            history = format_conversation_history(state.get("conversation_history") or [])
            prompt = RAG_ANSWER_PROMPT.format_messages(
                history=history,
                context=state["context_text"],
                question=state.get("original_query", ""),
            )
            resp = await llm.ainvoke(prompt)
            answer = str(resp.content).strip() or INSUFFICIENT_INFO_MSG
            llm_ms = (time.perf_counter() - t0) * 1000
            return {
                "generated_answer": answer,
                "llm_latency_ms": state.get("llm_latency_ms", 0.0) + llm_ms,
                "trace": trace,
            }
        except Exception as exc:
            logger.error("answer_generator failed", extra={"extra_data": {"error": str(exc)}})
            return {
                "generated_answer": f"Unable to generate answer due to LLM error: {exc}",
                "error": str(exc),
                "trace": trace,
            }

    async def grounding_validator(self, state: AgenticRAGState) -> Dict[str, Any]:
        trace = self._append_trace(state, "grounding_validator")
        answer = state.get("generated_answer", "")
        if not state.get("context_text") or INSUFFICIENT_INFO_MSG in answer:
            return {"is_grounded": True, "trace": trace}

        try:
            llm = get_llm(
                provider=state.get("llm_provider"),
                model_name=state.get("llm_model"),
                temperature=0.0,
                max_output_tokens=16,
            )
            prompt = GROUNDING_CHECK_PROMPT.format_messages(context=state["context_text"], answer=answer)
            resp = await llm.ainvoke(prompt)
            verdict = str(resp.content).strip().upper()
            is_grounded = "UNGROUNDED" not in verdict
            return {"is_grounded": is_grounded, "trace": trace}
        except Exception:
            return {"is_grounded": True, "trace": trace}

    async def citation_validator(self, state: AgenticRAGState) -> Dict[str, Any]:
        trace = self._append_trace(state, "citation_validator")
        chunks = state.get("relevant_chunks") or []
        answer = state.get("generated_answer", "")
        citations = extract_and_validate_citations(answer, chunks)
        return {"citations": citations, "trace": trace}

    async def final_response(self, state: AgenticRAGState) -> Dict[str, Any]:
        trace = self._append_trace(state, "final_response")
        if not state.get("is_relevant") and not state.get("generated_answer"):
            return {"final_answer": INSUFFICIENT_INFO_MSG, "citations": [], "trace": trace}
        answer = state.get("generated_answer") or INSUFFICIENT_INFO_MSG
        if state.get("is_grounded") is False:
            answer = (
                f"{answer}\n\n*Note: Some parts of this response could not be strictly verified against the retrieved sources.*"
            )
        return {"final_answer": answer, "trace": trace}
