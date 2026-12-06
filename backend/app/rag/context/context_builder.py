from typing import List

from app.retrieval.semantic.vector_search import RetrievedChunk


def build_context_string(chunks: List[RetrievedChunk], max_chars: int = 16000) -> str:
    """Format retrieved chunks into numbered source blocks for LLM grounding."""
    if not chunks:
        return ""
    blocks: List[str] = []
    total_len = 0
    for idx, chunk in enumerate(chunks, start=1):
        page_info = f" | Page {chunk.page_number}" if chunk.page_number is not None else ""
        header = f"[{idx}] Source: {chunk.filename}{page_info}"
        block = f"{header}\n{chunk.content}\n"
        if total_len + len(block) > max_chars:
            break
        blocks.append(block)
        total_len += len(block)
    return "\n".join(blocks)


def format_conversation_history(messages: List[dict], max_turns: int = 6) -> str:
    """Format recent conversation turns within context budget."""
    if not messages:
        return "None"
    recent = messages[-(max_turns * 2) :]
    return "\n".join(f"{m['role'].capitalize()}: {m['content']}" for m in recent)
