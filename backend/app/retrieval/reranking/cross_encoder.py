import asyncio
import threading
from functools import lru_cache
from typing import TYPE_CHECKING, List

from app.core.config import get_settings
from app.core.logging import get_logger
from app.retrieval.semantic.vector_search import RetrievedChunk

if TYPE_CHECKING:
    from sentence_transformers import CrossEncoder

logger = get_logger(__name__)


class CrossEncoderReranker:
    """Reranks candidate chunks using a Hugging Face CrossEncoder model (BAAI/bge-reranker-base)."""

    def __init__(self, model_name: str):
        self.model_name = model_name
        self._model: "CrossEncoder | None" = None
        self._lock = threading.Lock()

    def _load_model(self) -> "CrossEncoder":
        if self._model is None:
            with self._lock:
                if self._model is None:
                    from sentence_transformers import CrossEncoder

                    logger.info("Loading cross-encoder reranker", extra={"extra_data": {"model": self.model_name}})
                    self._model = CrossEncoder(
                        self.model_name,
                        device="cpu",
                        automodel_args={"low_cpu_mem_usage": False},
                    )
        return self._model

    def rerank(self, query: str, chunks: List[RetrievedChunk], top_k: int = 5) -> List[RetrievedChunk]:
        if not chunks:
            return []
        model = self._load_model()
        pairs = [(query, chunk.content) for chunk in chunks]
        scores = model.predict(pairs)
        for chunk, score in zip(chunks, scores):
            chunk.rerank_score = float(score)
        sorted_chunks = sorted(chunks, key=lambda c: c.rerank_score or 0.0, reverse=True)
        return sorted_chunks[:top_k]

    async def arerank(self, query: str, chunks: List[RetrievedChunk], top_k: int = 5) -> List[RetrievedChunk]:
        return await asyncio.to_thread(self.rerank, query, chunks, top_k)


@lru_cache()
def get_reranker() -> CrossEncoderReranker:
    settings = get_settings()
    return CrossEncoderReranker(model_name=settings.RERANKER_MODEL)
