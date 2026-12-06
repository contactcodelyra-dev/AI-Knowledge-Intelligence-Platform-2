from dataclasses import dataclass, field
from typing import Any, Dict, List, Literal, Optional

import tiktoken
from langchain_text_splitters import CharacterTextSplitter, RecursiveCharacterTextSplitter


@dataclass
class TextChunk:
    content: str
    chunk_index: int
    page_number: Optional[int] = None
    source_url: Optional[str] = None
    metadata: Dict[str, Any] = field(default_factory=dict)


class DocumentChunker:
    """Configurable text chunker supporting token-aware, recursive, and fixed-size splitting."""

    def __init__(
        self,
        chunk_size: int = 700,
        chunk_overlap: int = 100,
        strategy: Literal["token", "recursive", "fixed"] = "token",
    ):
        if chunk_overlap >= chunk_size:
            raise ValueError("chunk_overlap must be smaller than chunk_size.")
        self.chunk_size = chunk_size
        self.chunk_overlap = chunk_overlap
        self.strategy = strategy
        try:
            self._tokenizer = tiktoken.get_encoding("cl100k_base")
        except Exception:
            self._tokenizer = None

    def _token_length(self, text: str) -> int:
        if self._tokenizer is not None:
            return len(self._tokenizer.encode(text))
        return max(1, int(len(text.split()) * 1.3))

    def split_text(self, text: str) -> List[str]:
        if not text.strip():
            return []
        if self.strategy == "fixed":
            splitter = CharacterTextSplitter(
                separator="\n",
                chunk_size=self.chunk_size,
                chunk_overlap=self.chunk_overlap,
                length_function=self._token_length,
            )
            return splitter.split_text(text)
        if self.strategy == "recursive":
            splitter = RecursiveCharacterTextSplitter(
                chunk_size=self.chunk_size * 4,  # approx chars
                chunk_overlap=self.chunk_overlap * 4,
            )
            return splitter.split_text(text)
        # Default: token-aware recursive splitting
        splitter = RecursiveCharacterTextSplitter(
            chunk_size=self.chunk_size,
            chunk_overlap=self.chunk_overlap,
            length_function=self._token_length,
            separators=["\n\n", "\n", ". ", " ", ""],
        )
        return splitter.split_text(text)

    def chunk_segments(
        self,
        segments: List[Dict[str, Any]],
        base_metadata: Optional[Dict[str, Any]] = None,
    ) -> List[TextChunk]:
        chunks: List[TextChunk] = []
        idx = 0
        for seg in segments:
            seg_text = seg.get("text", "")
            page_number = seg.get("page_number")
            source_url = seg.get("source_url")
            seg_meta = {**(base_metadata or {}), **(seg.get("metadata") or {})}
            for piece in self.split_text(seg_text):
                if piece.strip():
                    chunks.append(
                        TextChunk(
                            content=piece.strip(),
                            chunk_index=idx,
                            page_number=page_number,
                            source_url=source_url,
                            metadata=seg_meta,
                        )
                    )
                    idx += 1
        return chunks
