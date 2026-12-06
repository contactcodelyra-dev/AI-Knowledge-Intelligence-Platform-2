from typing import Dict, List

from app.retrieval.semantic.vector_search import RetrievedChunk


def reciprocal_rank_fusion(
    ranked_lists: List[List[RetrievedChunk]],
    k: int = 60,
) -> List[RetrievedChunk]:
    """
    Combine multiple ranked retrieval lists using Reciprocal Rank Fusion:
        RRF(d) = SUM(1 / (k + rank(d)))
    Deduplicates by chunk_id and preserves highest metadata/scores.
    """
    scores: Dict[str, float] = {}
    chunk_map: Dict[str, RetrievedChunk] = {}

    for result_list in ranked_lists:
        for rank_idx, chunk in enumerate(result_list, start=1):
            cid = chunk.chunk_id
            scores[cid] = scores.get(cid, 0.0) + (1.0 / (k + rank_idx))
            if cid not in chunk_map:
                chunk_map[cid] = chunk
            else:
                existing = chunk_map[cid]
                if chunk.semantic_score is not None and existing.semantic_score is None:
                    existing.semantic_score = chunk.semantic_score
                if chunk.keyword_score is not None and existing.keyword_score is None:
                    existing.keyword_score = chunk.keyword_score

    fused: List[RetrievedChunk] = []
    for cid, total_score in sorted(scores.items(), key=lambda item: item[1], reverse=True):
        item = chunk_map[cid]
        item.rrf_score = total_score
        fused.append(item)
    return fused
