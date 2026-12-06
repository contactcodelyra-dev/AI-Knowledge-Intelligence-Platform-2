import asyncio
import threading
from functools import lru_cache
from typing import TYPE_CHECKING, List

from app.core.config import get_settings
from app.core.logging import get_logger

if TYPE_CHECKING:
    from sentence_transformers import SentenceTransformer

logger = get_logger(__name__)


class EmbeddingService:
    """Manages SentenceTransformer embedding generation with dimension validation."""

    def __init__(self, model_name: str, expected_dimension: int):
        self.model_name = model_name
        self.expected_dimension = expected_dimension
        self._model: "SentenceTransformer | None" = None
        self._lock = threading.Lock()

    def _load_model(self) -> "SentenceTransformer":
        if self._model is None:
            with self._lock:
                if self._model is None:
                    from sentence_transformers import SentenceTransformer

                    logger.info("Loading embedding model", extra={"extra_data": {"model": self.model_name}})
                    self._model = SentenceTransformer(
                        self.model_name,
                        device="cpu",
                        model_kwargs={"low_cpu_mem_usage": False},
                    )
        return self._model

    def embed_texts(self, texts: List[str], batch_size: int = 32) -> List[List[float]]:
        if not texts:
            return []
        model = self._load_model()
        vectors = model.encode(texts, batch_size=batch_size, normalize_embeddings=True, show_progress_bar=False)
        result = [vec.tolist() for vec in vectors]
        if result and len(result[0]) != self.expected_dimension:
            raise ValueError(
                f"Embedding dimension mismatch: expected {self.expected_dimension}, got {len(result[0])} "
                f"for model {self.model_name}."
            )
        return result

    async def aembed_texts(self, texts: List[str], batch_size: int = 32) -> List[List[float]]:
        return await asyncio.to_thread(self.embed_texts, texts, batch_size)

    def embed_query(self, query: str) -> List[float]:
        # BGE models benefit from query instruction prefix for retrieval
        prefixed = f"Represent this sentence for searching relevant passages: {query}" if "bge" in self.model_name.lower() else query
        return self.embed_texts([prefixed])[0]

    async def aembed_query(self, query: str) -> List[float]:
        return await asyncio.to_thread(self.embed_query, query)


@lru_cache()
def get_embedding_service() -> EmbeddingService:
    settings = get_settings()
    return EmbeddingService(
        model_name=settings.EMBEDDING_MODEL,
        expected_dimension=settings.EMBEDDING_DIMENSION,
    )
