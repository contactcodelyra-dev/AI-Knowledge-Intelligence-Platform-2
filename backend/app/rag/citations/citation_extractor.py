import re
from typing import List

from app.retrieval.semantic.vector_search import RetrievedChunk
from app.schemas.schemas import Citation


def extract_and_validate_citations(answer: str, chunks: List[RetrievedChunk]) -> List[Citation]:
    """
    Extract bracketed citation indices (e.g. [1], [2]) from the answer and map them
    strictly to retrieved chunks. Never invents page numbers or document IDs.
    """
    if not chunks:
        return []

    referenced_indices = set()
    for match in re.findall(r"\[(\d+)\]", answer):
        idx = int(match)
        if 1 <= idx <= len(chunks):
            referenced_indices.add(idx)

    # If the answer did not include explicit [n] markers but used context, attach top cited chunks
    if not referenced_indices and "does not contain sufficient information" not in answer.lower():
        referenced_indices = set(range(1, min(len(chunks), 3) + 1))

    citations: List[Citation] = []
    seen_chunk_ids = set()
    for idx in sorted(referenced_indices):
        chunk = chunks[idx - 1]
        if chunk.chunk_id in seen_chunk_ids:
            continue
        seen_chunk_ids.add(chunk.chunk_id)
        score = chunk.rerank_score if chunk.rerank_score is not None else (chunk.rrf_score or chunk.semantic_score)
        citations.append(
            Citation(
                document_id=chunk.document_id,
                document_name=chunk.filename,
                knowledge_base_id=chunk.knowledge_base_id,
                chunk_id=chunk.chunk_id,
                page_number=chunk.page_number,
                source_url=chunk.source_url,
                relevant_text=chunk.content[:600],
                score=round(float(score), 4) if score is not None else None,
            )
        )
    return citations
