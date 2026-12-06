# Enterprise-Grade AI Knowledge Intelligence Platform

**Advanced RAG System with Hybrid Search, LangGraph Agentic Retrieval, Source Citations & RAGAS Evaluation**

## 1. Introduction & Problem Statement
Organizations and knowledge workers store critical information across PDFs, Word documents, spreadsheets, presentations, and web pages. Manual search is slow, and basic LLM wrappers hallucinate or lack source grounding.

This platform transforms unstructured documents into **private, searchable, citation-grounded knowledge bases** powered by **Supabase PostgreSQL + pgvector**, **PostgreSQL Full-Text Search**, **Cross-Encoder reranking**, **LangGraph agentic workflows**, **Google Gemini**, and **RAGAS evaluation**.

## 2. Key Features
- **Multi-Format Ingestion**: PDF, DOCX, PPTX, TXT, Markdown, CSV, XLSX, JSON, JSONL, HTML, XML, RTF, EPUB, public Website URLs (SSRF-protected), and plain text.
- **Unified Supabase Stack**: PostgreSQL relational schema, `pgvector` (384-dim HNSW cosine index), PostgreSQL `tsvector` Full-Text Search, Supabase Auth (JWT + RLS), and Supabase Storage.
- **Hybrid Search + RRF + Reranking**: Parallel semantic + keyword retrieval fused with Reciprocal Rank Fusion (`k=60`) and reranked with `BAAI/bge-reranker-base`.
- **LangGraph 9-Node Agentic RAG**: Query Analyzer -> Query Rewriter -> Hybrid Retriever -> Relevance Grader (bounded retry max 2) -> Context Builder -> Answer Generator -> Grounding Validator -> Citation Validator -> Final Response.
- **Interactive Citations**: Clickable source badges showing document name, page number, relevance score, and retrieved passage.
- **RAGAS Evaluation**: Automated benchmarking of Faithfulness, Answer Relevancy, Context Precision, and Context Recall across 5 retrieval modes.

## 3. Architecture
```text
User -> Next.js Frontend (Vercel)
          |
          v
     FastAPI Backend (Render)
          |
          +--> Document Ingestion (Parse -> Clean -> Token Chunk -> BGE Embeddings)
          |
          +--> LangGraph Agentic RAG
          |       |-- Semantic Search (pgvector)
          |       |-- Keyword Search (PostgreSQL FTS)
          |       |-- RRF Fusion + Cross-Encoder Reranking
          |       |-- Gemini LLM + Grounding & Citation Validation
          |
          +--> Supabase (PostgreSQL, pgvector, Auth, Storage)
```

## 4. Tech Stack
- **Frontend**: Next.js 15 (App Router), React 19, TypeScript, Tailwind CSS, Lucide Icons, TanStack Query, Recharts
- **Backend**: Python 3.11, FastAPI, SQLAlchemy (asyncpg), Pydantic, LangChain, LangGraph, Sentence Transformers
- **Database & Auth**: Supabase PostgreSQL, `pgvector`, PostgreSQL FTS, Supabase Auth, Supabase Storage
- **AI & Eval**: Google Gemini API (`gemini-2.5-flash`), `BAAI/bge-small-en-v1.5`, `BAAI/bge-reranker-base`, RAGAS

## 5. Quick Start
For a complete, beginner-friendly Windows 10/11 walkthrough covering software installation, Supabase setup, Gemini API keys, local execution, Docker, Vercel, Render, and troubleshooting, read:

👉 **[docs/START_HERE.md](docs/START_HERE.md)**

## 6. Additional Documentation
- [Architecture Overview](docs/architecture.md)
- [Database & pgvector Schema](docs/database.md)
- [Security & SSRF Protection](docs/security.md)
- [Deployment Guide](docs/deployment.md)
