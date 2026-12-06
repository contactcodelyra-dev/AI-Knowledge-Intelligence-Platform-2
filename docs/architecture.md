# Architecture Overview

## High-Level Components
1. **Next.js Frontend (`frontend/`)**: App Router UI with Supabase Auth session handling, TanStack Query data fetching, and Recharts visualizations.
2. **FastAPI Backend (`backend/`)**: Stateless REST API handling JWT validation, background document ingestion, hybrid retrieval, LangGraph orchestration, and RAGAS evaluation.
3. **Supabase**:
   - **PostgreSQL + pgvector**: Relational tables + 384-dim HNSW vector index + `tsvector` GIN full-text search index.
   - **Auth**: User registration, login, password reset, and JWT issuance.
   - **Storage**: Private `knowledge-documents` bucket for raw uploaded files.

## LangGraph Agentic RAG Workflow
1. `query_analyzer`: Classifies query intent (factual, comparative, summarization).
2. `query_rewriter`: Normalizes follow-up questions using conversation history.
3. `hybrid_retriever`: Runs pgvector semantic search + PostgreSQL FTS + RRF (`k=60`) + Cross-Encoder reranking (`BAAI/bge-reranker-base`).
4. `document_relevance_grader`: Evaluates whether retrieved chunks answer the query; routes back to `query_rewriter` up to `MAX_RETRIEVAL_RETRIES=2` if irrelevant.
5. `context_builder`: Formats top chunks into numbered source blocks within context budget.
6. `answer_generator`: Generates grounded answer using Google Gemini (or optional Ollama).
7. `grounding_validator`: Verifies claims against retrieved context.
8. `citation_validator`: Maps inline `[n]` markers strictly to retrieved chunk metadata.
9. `final_response`: Returns final answer, citations, and execution trace.
