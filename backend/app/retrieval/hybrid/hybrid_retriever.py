import time
from dataclasses import dataclass
from typing import List
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.retrieval.fusion.rrf import reciprocal_rank_fusion
from app.retrieval.keyword.fts_search import keyword_search
from app.retrieval.reranking.cross_encoder import get_reranker
from app.retrieval.semantic.vector_search import RetrievedChunk, semantic_search


@dataclass
class HybridRetrievalResult:
    chunks: List[RetrievedChunk]
    retrieval_latency_ms: float
    reranking_latency_ms: float
    total_candidates: int


async def hybrid_retrieve(
    db: AsyncSession,
    query: str,
    knowledge_base_id: UUID,
    user_id: UUID,
    semantic_top_k: int | None = None,
    keyword_top_k: int | None = None,
    rrf_k: int | None = None,
    rerank_top_k: int | None = None,
    reranker_enabled: bool | None = None,
    mode: str = "hybrid_rerank",
) -> HybridRetrievalResult:
    """
    Execute retrieval in one of the supported modes:
    - 'semantic': Semantic vector search only
    - 'keyword': PostgreSQL Full-Text Search only
    - 'hybrid': Semantic + Keyword + RRF
    - 'hybrid_rerank' / 'agentic_rag': Hybrid + Cross-Encoder reranking
    """
    settings = get_settings()
    s_k = semantic_top_k or settings.SEMANTIC_TOP_K
    k_k = keyword_top_k or settings.KEYWORD_TOP_K
    fusion_k = rrf_k or settings.RRF_K
    r_top_k = rerank_top_k or settings.RERANK_TOP_K
    use_reranker = settings.RERANKER_ENABLED if reranker_enabled is None else reranker_enabled

    t0 = time.perf_counter()

    if mode == "semantic":
        sem_results = await semantic_search(db, query, knowledge_base_id, user_id, top_k=r_top_k)
        return HybridRetrievalResult(
            chunks=sem_results,
            retrieval_latency_ms=(time.perf_counter() - t0) * 1000,
            reranking_latency_ms=0.0,
            total_candidates=len(sem_results),
        )

    if mode == "keyword":
        kw_results = await keyword_search(db, query, knowledge_base_id, user_id, top_k=r_top_k)
        return HybridRetrievalResult(
            chunks=kw_results,
            retrieval_latency_ms=(time.perf_counter() - t0) * 1000,
            reranking_latency_ms=0.0,
            total_candidates=len(kw_results),
        )

    # Note: AsyncSession cannot share one connection concurrently across two tasks;
    # run sequentially or via separate sessions. Running sequentially on one session is safe and fast.
    sem_results = await semantic_search(db, query, knowledge_base_id, user_id, top_k=s_k)
    kw_results = await keyword_search(db, query, knowledge_base_id, user_id, top_k=k_k)

    fused = reciprocal_rank_fusion([sem_results, kw_results], k=fusion_k)
    retrieval_ms = (time.perf_counter() - t0) * 1000

    if mode == "hybrid" or not use_reranker or not fused:
        return HybridRetrievalResult(
            chunks=fused[:r_top_k],
            retrieval_latency_ms=retrieval_ms,
            reranking_latency_ms=0.0,
            total_candidates=len(fused),
        )

    t1 = time.perf_counter()
    reranker = get_reranker()
    reranked = await reranker.arerank(query, fused[: max(s_k, 15)], top_k=r_top_k)
    rerank_ms = (time.perf_counter() - t1) * 1000

    return HybridRetrievalResult(
        chunks=reranked,
        retrieval_latency_ms=retrieval_ms,
        reranking_latency_ms=rerank_ms,
        total_candidates=len(fused),
    )
