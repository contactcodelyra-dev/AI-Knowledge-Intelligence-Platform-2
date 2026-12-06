import csv
import io
import json
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional

import fitz  # PyMuPDF
import httpx
import markdown
import openpyxl
import pandas as pd
from bs4 import BeautifulSoup
from docx import Document as DocxDocument
from ebooklib import epub
from pptx import Presentation
from striprtf.striprtf import rtf_to_text

from app.core.security import validate_url_ssrf


@dataclass
class ParsedSegment:
    """Represents an extracted text segment with optional page number and metadata."""

    text: str
    page_number: Optional[int] = None
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class ParsedDocument:
    """Result of parsing a document or URL."""

    segments: List[ParsedSegment]
    metadata: Dict[str, Any] = field(default_factory=dict)


SUPPORTED_EXTENSIONS = {
    ".pdf", ".docx", ".pptx", ".txt", ".md", ".markdown",
    ".csv", ".xlsx", ".json", ".jsonl", ".html", ".htm",
    ".xml", ".rtf", ".epub",
}

ALLOWED_MIME_PREFIXES = (
    "application/pdf",
    "application/vnd.openxmlformats-officedocument",
    "application/msword",
    "application/vnd.ms-",
    "text/",
    "application/json",
    "application/xml",
    "application/rtf",
    "application/epub+zip",
    "application/octet-stream",
)


def validate_file_format(filename: str, mime_type: Optional[str]) -> str:
    """Validate extension and MIME type; return normalized extension."""
    ext = Path(filename).suffix.lower()
    if ext not in SUPPORTED_EXTENSIONS:
        raise ValueError(f"Unsupported file extension '{ext}'. Supported: {sorted(SUPPORTED_EXTENSIONS)}")
    if mime_type and not any(mime_type.lower().startswith(prefix) for prefix in ALLOWED_MIME_PREFIXES):
        raise ValueError(f"Unsupported MIME type '{mime_type}'.")
    return ext


def parse_pdf(data: bytes) -> ParsedDocument:
    segments: List[ParsedSegment] = []
    doc = fitz.open(stream=data, filetype="pdf")
    try:
        meta = dict(doc.metadata or {})
        meta["page_count"] = len(doc)
        for page_idx, page in enumerate(doc, start=1):
            text = page.get_text("text") or ""
            if text.strip():
                segments.append(ParsedSegment(text=text, page_number=page_idx))
    finally:
        doc.close()
    return ParsedDocument(segments=segments, metadata=meta)


def parse_docx(data: bytes) -> ParsedDocument:
    doc = DocxDocument(io.BytesIO(data))
    parts: List[str] = [p.text for p in doc.paragraphs if p.text.strip()]
    for table in doc.tables:
        for row in table.rows:
            row_text = " | ".join(cell.text.strip() for cell in row.cells if cell.text.strip())
            if row_text:
                parts.append(row_text)
    text = "\n".join(parts)
    return ParsedDocument(
        segments=[ParsedSegment(text=text)] if text.strip() else [],
        metadata={"paragraphs": len(doc.paragraphs), "tables": len(doc.tables)},
    )


def parse_pptx(data: bytes) -> ParsedDocument:
    prs = Presentation(io.BytesIO(data))
    segments: List[ParsedSegment] = []
    for idx, slide in enumerate(prs.slides, start=1):
        slide_texts: List[str] = []
        for shape in slide.shapes:
            if hasattr(shape, "text") and shape.text.strip():
                slide_texts.append(shape.text.strip())
        if slide_texts:
            segments.append(ParsedSegment(text="\n".join(slide_texts), page_number=idx))
    return ParsedDocument(segments=segments, metadata={"slide_count": len(prs.slides)})


def parse_txt(data: bytes) -> ParsedDocument:
    text = data.decode("utf-8", errors="replace")
    return ParsedDocument(segments=[ParsedSegment(text=text)] if text.strip() else [])


def parse_markdown(data: bytes) -> ParsedDocument:
    raw = data.decode("utf-8", errors="replace")
    html = markdown.markdown(raw)
    soup = BeautifulSoup(html, "html.parser")
    text = soup.get_text(separator="\n")
    return ParsedDocument(segments=[ParsedSegment(text=text)] if text.strip() else [])


def parse_csv(data: bytes) -> ParsedDocument:
    text_stream = io.StringIO(data.decode("utf-8", errors="replace"))
    reader = csv.reader(text_stream)
    rows = [" | ".join(row) for row in reader if any(cell.strip() for cell in row)]
    text = "\n".join(rows)
    return ParsedDocument(segments=[ParsedSegment(text=text)] if text.strip() else [], metadata={"rows": len(rows)})


def parse_xlsx(data: bytes) -> ParsedDocument:
    wb = openpyxl.load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    segments: List[ParsedSegment] = []
    for idx, sheet_name in enumerate(wb.sheetnames, start=1):
        df = pd.read_excel(io.BytesIO(data), sheet_name=sheet_name)
        if not df.empty:
            text = f"Sheet: {sheet_name}\n" + df.to_csv(index=False, sep="|")
            segments.append(ParsedSegment(text=text, page_number=idx, metadata={"sheet": sheet_name}))
    wb.close()
    return ParsedDocument(segments=segments, metadata={"sheets": len(segments)})


def parse_json(data: bytes) -> ParsedDocument:
    raw = data.decode("utf-8", errors="replace")
    parsed = json.loads(raw)
    formatted = json.dumps(parsed, indent=2, ensure_ascii=False)
    return ParsedDocument(segments=[ParsedSegment(text=formatted)] if formatted.strip() else [])


def parse_jsonl(data: bytes) -> ParsedDocument:
    lines = data.decode("utf-8", errors="replace").splitlines()
    records = []
    for line in lines:
        if line.strip():
            records.append(json.dumps(json.loads(line), ensure_ascii=False))
    text = "\n".join(records)
    return ParsedDocument(segments=[ParsedSegment(text=text)] if text.strip() else [], metadata={"records": len(records)})


def parse_html(data: bytes) -> ParsedDocument:
    raw = data.decode("utf-8", errors="replace")
    soup = BeautifulSoup(raw, "lxml")
    for tag in soup(["script", "style", "noscript"]):
        tag.decompose()
    title = soup.title.string.strip() if soup.title and soup.title.string else None
    text = soup.get_text(separator="\n")
    meta = {"title": title} if title else {}
    return ParsedDocument(segments=[ParsedSegment(text=text)] if text.strip() else [], metadata=meta)


def parse_xml(data: bytes) -> ParsedDocument:
    raw = data.decode("utf-8", errors="replace")
    root = ET.fromstring(raw)
    texts = [elem.text.strip() for elem in root.iter() if elem.text and elem.text.strip()]
    text = "\n".join(texts)
    return ParsedDocument(segments=[ParsedSegment(text=text)] if text.strip() else [], metadata={"root_tag": root.tag})


def parse_rtf(data: bytes) -> ParsedDocument:
    raw = data.decode("utf-8", errors="replace")
    text = rtf_to_text(raw)
    return ParsedDocument(segments=[ParsedSegment(text=text)] if text.strip() else [])


def parse_epub(data: bytes) -> ParsedDocument:
    import tempfile
    segments: List[ParsedSegment] = []
    with tempfile.NamedTemporaryFile(suffix=".epub", delete=True) as tmp:
        tmp.write(data)
        tmp.flush()
        book = epub.read_epub(tmp.name)
        chapter_idx = 0
        for item in book.get_items():
            if item.get_type() == 9:  # ITEM_DOCUMENT
                chapter_idx += 1
                soup = BeautifulSoup(item.get_content(), "html.parser")
                text = soup.get_text(separator="\n")
                if text.strip():
                    segments.append(ParsedSegment(text=text, page_number=chapter_idx))
    return ParsedDocument(segments=segments, metadata={"chapters": len(segments)})


PARSERS = {
    ".pdf": parse_pdf,
    ".docx": parse_docx,
    ".pptx": parse_pptx,
    ".txt": parse_txt,
    ".md": parse_markdown,
    ".markdown": parse_markdown,
    ".csv": parse_csv,
    ".xlsx": parse_xlsx,
    ".json": parse_json,
    ".jsonl": parse_jsonl,
    ".html": parse_html,
    ".htm": parse_html,
    ".xml": parse_xml,
    ".rtf": parse_rtf,
    ".epub": parse_epub,
}


def parse_document_bytes(data: bytes, extension: str) -> ParsedDocument:
    """Dispatch document bytes to the format-specific parser."""
    ext = extension.lower()
    parser = PARSERS.get(ext)
    if not parser:
        raise ValueError(f"No parser registered for extension '{ext}'.")
    return parser(data)


async def fetch_and_parse_url(url: str, timeout: float = 20.0) -> ParsedDocument:
    """Fetch a public website URL safely (with SSRF protection) and extract readable text."""
    safe_url = validate_url_ssrf(url)
    async with httpx.AsyncClient(timeout=timeout, follow_redirects=False) as client:
        response = await client.get(safe_url, headers={"User-Agent": "EnterpriseAIKnowledgeBot/1.0"})
        if response.is_redirect:
            location = response.headers.get("location", "")
            safe_redirect = validate_url_ssrf(location)
            response = await client.get(safe_redirect, headers={"User-Agent": "EnterpriseAIKnowledgeBot/1.0"})
        response.raise_for_status()
        content_type = response.headers.get("content-type", "").lower()
        if "html" in content_type or "text" in content_type:
            parsed = parse_html(response.content)
            parsed.metadata["source_url"] = safe_url
            return parsed
        raise ValueError(f"Unsupported URL content-type: {content_type}")
