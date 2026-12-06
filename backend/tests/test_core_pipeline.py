import json
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi import HTTPException

from app.core.config import Settings
from app.core.security import validate_url_ssrf, verify_supabase_token
from app.ingestion.chunkers.text_chunker import DocumentChunker
from app.ingestion.cleaners.text_cleaner import clean_text
from app.ingestion.parsers.document_parser import parse_document_bytes, validate_file_format
from app.rag.citations.citation_extractor import extract_and_validate_citations
from app.retrieval.fusion.rrf import reciprocal_rank_fusion
from app.retrieval.semantic.vector_search import RetrievedChunk


@pytest.mark.asyncio
async def test_supabase_token_verification_valid_and_invalid():
    settings = Settings(SUPABASE_URL="https://example.supabase.co", SUPABASE_ANON_KEY="anon-key")

    ok_resp = MagicMock()
    ok_resp.status_code = 200
    ok_resp.json.return_value = {"id": "11111111-1111-1111-1111-111111111111", "email": "user@example.com", "role": "authenticated"}

    with patch("app.core.security.httpx.AsyncClient") as mock_client_cls:
        mock_client = AsyncMock()
        mock_client.get.return_value = ok_resp
        mock_client_cls.return_value.__aenter__.return_value = mock_client

        user = await verify_supabase_token("valid-token", settings)
        assert user.id == "11111111-1111-1111-1111-111111111111"
        assert user.email == "user@example.com"

    bad_resp = MagicMock()
    bad_resp.status_code = 401
    with patch("app.core.security.httpx.AsyncClient") as mock_client_cls:
        mock_client = AsyncMock()
        mock_client.get.return_value = bad_resp
        mock_client_cls.return_value.__aenter__.return_value = mock_client

        with pytest.raises(HTTPException) as exc:
            await verify_supabase_token("invalid.token.here", settings)
        assert exc.value.status_code == 401


def test_ssrf_protection_blocks_private_and_localhost():
    for bad_url in [
        "http://localhost:8000/admin",
        "http://127.0.0.1/secret",
        "http://169.254.169.254/latest/meta-data/",
        "file:///etc/passwd",
    ]:
        with pytest.raises(ValueError):
            validate_url_ssrf(bad_url)


def test_document_parsing_multi_format():
    assert validate_file_format("report.pdf", "application/pdf") == ".pdf"
    with pytest.raises(ValueError):
        validate_file_format("malware.exe", "application/octet-stream")

    txt_parsed = parse_document_bytes(b"Hello\nWorld", ".txt")
    assert txt_parsed.segments[0].text == "Hello\nWorld"

    json_parsed = parse_document_bytes(json.dumps({"key": "value"}).encode(), ".json")
    assert '"key": "value"' in json_parsed.segments[0].text

    csv_parsed = parse_document_bytes(b"col1,col2\nval1,val2", ".csv")
    assert "col1 | col2" in csv_parsed.segments[0].text


def test_text_cleaning_and_chunking():
    dirty = "Hello\x00   world!\n\n\n\nSecond   line."
    cleaned = clean_text(dirty)
    assert "\x00" not in cleaned
    assert "Hello world!" in cleaned

    chunker = DocumentChunker(chunk_size=20, chunk_overlap=5, strategy="token")
    long_text = " ".join([f"sentence{i}" for i in range(60)])
    chunks = chunker.chunk_segments([{"text": long_text, "page_number": 3}])
    assert len(chunks) > 1
    assert all(c.page_number == 3 for c in chunks)


def test_reciprocal_rank_fusion_dedup_and_order():
    c1 = RetrievedChunk("c1", "d1", "kb1", "a.pdf", "chunk 1", 0, page_number=1, semantic_score=0.9)
    c2 = RetrievedChunk("c2", "d1", "kb1", "a.pdf", "chunk 2", 1, page_number=2, semantic_score=0.8)
    c2_kw = RetrievedChunk("c2", "d1", "kb1", "a.pdf", "chunk 2", 1, page_number=2, keyword_score=0.7)
    c3 = RetrievedChunk("c3", "d2", "kb1", "b.pdf", "chunk 3", 0, page_number=1, keyword_score=0.6)

    fused = reciprocal_rank_fusion([[c1, c2], [c2_kw, c3]], k=60)
    # c2 appears in both lists, so it should rank first
    assert fused[0].chunk_id == "c2"
    assert len(fused) == 3
    assert fused[0].semantic_score == 0.8
    assert fused[0].keyword_score == 0.7


def test_citation_extraction_grounded_and_no_fabrication():
    chunks = [
        RetrievedChunk("c1", "d1", "kb1", "arch.pdf", "pgvector stores embeddings.", 0, page_number=4, rerank_score=0.95),
        RetrievedChunk("c2", "d2", "kb1", "sec.pdf", "RLS isolates user data.", 1, page_number=2, rerank_score=0.88),
    ]
    # [99] is out of bounds and must be ignored
    citations = extract_and_validate_citations("The system uses pgvector [1] and RLS [2] [99].", chunks)
    assert len(citations) == 2
    assert citations[0].document_name == "arch.pdf"
    assert citations[0].page_number == 4
    assert citations[1].document_name == "sec.pdf"
    assert citations[1].page_number == 2
