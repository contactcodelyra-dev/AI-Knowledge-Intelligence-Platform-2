# Database & pgvector Architecture

All tables reside in the `public` schema in Supabase PostgreSQL (`supabase/migrations/001_initial_schema.sql`).

- `profiles`: User metadata synced via `on_auth_user_created` trigger.
- `knowledge_bases`: Per-user collections with configurable `chunk_size` and `chunk_overlap`.
- `documents`: Tracks file metadata, `content_hash` (SHA-256 deduplication), `status` (`uploaded`, `processing`, `indexed`, `failed`, `deleting`), and `processing_progress`.
- `document_chunks`: Stores chunk text, `page_number`, `embedding vector(384)` with HNSW cosine index (`m=16, ef_construction=64`), and generated `fts_vector tsvector` with GIN index.
- `conversations` & `messages`: Stores chat history and validated `citations` JSONB.
- `evaluation_datasets` & `evaluation_runs`: Stores RAGAS test sets and benchmark metrics.
- `user_settings` & `query_analytics`: Stores model/retrieval preferences and query latency telemetry.

All tables enforce **Row Level Security (RLS)** using `auth.uid() = user_id`.
