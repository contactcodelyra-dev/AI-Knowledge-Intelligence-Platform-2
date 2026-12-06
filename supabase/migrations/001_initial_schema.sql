-- ==============================================================================
-- Migration: 001_initial_schema.sql
-- Enterprise-Grade AI Knowledge Intelligence Platform
-- Supabase PostgreSQL + pgvector + Full-Text Search + Row Level Security (RLS)
-- ==============================================================================

-- 1. Enable required extensions
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";
CREATE EXTENSION IF NOT EXISTS "vector";

-- 2. Profiles table (linked to auth.users)
CREATE TABLE IF NOT EXISTS public.profiles (
    id UUID PRIMARY KEY REFERENCES auth.users(id) ON DELETE CASCADE,
    full_name TEXT,
    avatar_url TEXT,
    email TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Automatically create a profile when a new user signs up via Supabase Auth
CREATE OR REPLACE FUNCTION public.handle_new_user()
RETURNS TRIGGER AS $$
BEGIN
    INSERT INTO public.profiles (id, full_name, email)
    VALUES (
        NEW.id,
        COALESCE(NEW.raw_user_meta_data->>'full_name', ''),
        NEW.email
    )
    ON CONFLICT (id) DO NOTHING;

    INSERT INTO public.user_settings (user_id)
    VALUES (NEW.id)
    ON CONFLICT (user_id) DO NOTHING;

    RETURN NEW;
END;
$$ LANGUAGE plpgsql SECURITY DEFINER;

DROP TRIGGER IF EXISTS on_auth_user_created ON auth.users;
CREATE TRIGGER on_auth_user_created
    AFTER INSERT ON auth.users
    FOR EACH ROW EXECUTE FUNCTION public.handle_new_user();

-- 3. Knowledge Bases
CREATE TABLE IF NOT EXISTS public.knowledge_bases (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    user_id UUID NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    description TEXT DEFAULT '',
    embedding_model TEXT NOT NULL DEFAULT 'BAAI/bge-small-en-v1.5',
    chunk_size INTEGER NOT NULL DEFAULT 700,
    chunk_overlap INTEGER NOT NULL DEFAULT 100,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_knowledge_bases_user_id ON public.knowledge_bases(user_id);

-- 4. Documents
CREATE TABLE IF NOT EXISTS public.documents (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    knowledge_base_id UUID NOT NULL REFERENCES public.knowledge_bases(id) ON DELETE CASCADE,
    user_id UUID NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
    filename TEXT NOT NULL,
    file_type TEXT NOT NULL,
    mime_type TEXT,
    file_size BIGINT NOT NULL DEFAULT 0,
    storage_path TEXT,
    source_url TEXT,
    content_hash TEXT,
    status TEXT NOT NULL DEFAULT 'uploaded' CHECK (status IN ('uploaded', 'processing', 'indexed', 'failed', 'deleting')),
    processing_progress INTEGER NOT NULL DEFAULT 0,
    processing_error TEXT,
    chunk_count INTEGER NOT NULL DEFAULT 0,
    metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_documents_kb_id ON public.documents(knowledge_base_id);
CREATE INDEX IF NOT EXISTS idx_documents_user_id ON public.documents(user_id);
CREATE INDEX IF NOT EXISTS idx_documents_status ON public.documents(status);
CREATE INDEX IF NOT EXISTS idx_documents_content_hash ON public.documents(knowledge_base_id, content_hash);

-- 5. Document Chunks (with pgvector embedding & PostgreSQL tsvector for FTS)
-- Default embedding dimension: 384 for BAAI/bge-small-en-v1.5
CREATE TABLE IF NOT EXISTS public.document_chunks (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    document_id UUID NOT NULL REFERENCES public.documents(id) ON DELETE CASCADE,
    knowledge_base_id UUID NOT NULL REFERENCES public.knowledge_bases(id) ON DELETE CASCADE,
    user_id UUID NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
    content TEXT NOT NULL,
    chunk_index INTEGER NOT NULL,
    page_number INTEGER,
    source_url TEXT,
    metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
    embedding vector(384),
    embedding_model TEXT NOT NULL DEFAULT 'BAAI/bge-small-en-v1.5',
    fts_vector tsvector GENERATED ALWAYS AS (to_tsvector('english', coalesce(content, ''))) STORED,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_chunks_document_id ON public.document_chunks(document_id);
CREATE INDEX IF NOT EXISTS idx_chunks_kb_id ON public.document_chunks(knowledge_base_id);
CREATE INDEX IF NOT EXISTS idx_chunks_user_id ON public.document_chunks(user_id);
CREATE INDEX IF NOT EXISTS idx_chunks_fts ON public.document_chunks USING GIN (fts_vector);
-- HNSW index for fast cosine similarity search on pgvector
CREATE INDEX IF NOT EXISTS idx_chunks_embedding_hnsw
    ON public.document_chunks
    USING hnsw (embedding vector_cosine_ops)
    WITH (m = 16, ef_construction = 64);

-- 6. Conversations
CREATE TABLE IF NOT EXISTS public.conversations (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    user_id UUID NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
    knowledge_base_id UUID NOT NULL REFERENCES public.knowledge_bases(id) ON DELETE CASCADE,
    title TEXT NOT NULL DEFAULT 'New Conversation',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_conversations_user_id ON public.conversations(user_id);
CREATE INDEX IF NOT EXISTS idx_conversations_kb_id ON public.conversations(knowledge_base_id);

-- 7. Messages
CREATE TABLE IF NOT EXISTS public.messages (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    conversation_id UUID NOT NULL REFERENCES public.conversations(id) ON DELETE CASCADE,
    user_id UUID NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
    role TEXT NOT NULL CHECK (role IN ('user', 'assistant', 'system')),
    content TEXT NOT NULL,
    citations JSONB NOT NULL DEFAULT '[]'::jsonb,
    metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_messages_conversation_id ON public.messages(conversation_id);
CREATE INDEX IF NOT EXISTS idx_messages_user_id ON public.messages(user_id);

-- 8. Evaluation Datasets
CREATE TABLE IF NOT EXISTS public.evaluation_datasets (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    user_id UUID NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
    knowledge_base_id UUID NOT NULL REFERENCES public.knowledge_bases(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    description TEXT DEFAULT '',
    items JSONB NOT NULL DEFAULT '[]'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_eval_datasets_user_id ON public.evaluation_datasets(user_id);

-- 9. Evaluation Runs
CREATE TABLE IF NOT EXISTS public.evaluation_runs (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    user_id UUID NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
    dataset_id UUID NOT NULL REFERENCES public.evaluation_datasets(id) ON DELETE CASCADE,
    mode TEXT NOT NULL DEFAULT 'agentic_rag',
    status TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'running', 'completed', 'failed')),
    metrics JSONB NOT NULL DEFAULT '{}'::jsonb,
    results JSONB NOT NULL DEFAULT '[]'::jsonb,
    configuration JSONB NOT NULL DEFAULT '{}'::jsonb,
    error_message TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    completed_at TIMESTAMPTZ
);

CREATE INDEX IF NOT EXISTS idx_eval_runs_user_id ON public.evaluation_runs(user_id);
CREATE INDEX IF NOT EXISTS idx_eval_runs_dataset_id ON public.evaluation_runs(dataset_id);

-- 10. User Settings
CREATE TABLE IF NOT EXISTS public.user_settings (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    user_id UUID NOT NULL UNIQUE REFERENCES auth.users(id) ON DELETE CASCADE,
    preferred_model TEXT NOT NULL DEFAULT 'gemini-3.5-flash-lite',
    llm_provider TEXT NOT NULL DEFAULT 'gemini',
    temperature DOUBLE PRECISION NOT NULL DEFAULT 0.2,
    max_output_tokens INTEGER NOT NULL DEFAULT 2048,
    retrieval_settings JSONB NOT NULL DEFAULT '{
        "semantic_top_k": 20,
        "keyword_top_k": 20,
        "rrf_k": 60,
        "rerank_top_k": 5,
        "reranker_enabled": true,
        "chunk_size": 700,
        "chunk_overlap": 100
    }'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 11. Operational Metrics / Analytics Logs
CREATE TABLE IF NOT EXISTS public.query_analytics (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    user_id UUID NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
    knowledge_base_id UUID REFERENCES public.knowledge_bases(id) ON DELETE SET NULL,
    retrieval_latency_ms DOUBLE PRECISION DEFAULT 0,
    reranking_latency_ms DOUBLE PRECISION DEFAULT 0,
    llm_latency_ms DOUBLE PRECISION DEFAULT 0,
    total_latency_ms DOUBLE PRECISION DEFAULT 0,
    retrieved_count INTEGER DEFAULT 0,
    reranked_count INTEGER DEFAULT 0,
    retry_count INTEGER DEFAULT 0,
    tokens_used INTEGER DEFAULT 0,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_query_analytics_user_id ON public.query_analytics(user_id);

-- ==============================================================================
-- ROW LEVEL SECURITY (RLS) POLICIES
-- ==============================================================================

ALTER TABLE public.profiles ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.knowledge_bases ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.documents ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.document_chunks ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.conversations ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.messages ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.evaluation_datasets ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.evaluation_runs ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.user_settings ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.query_analytics ENABLE ROW LEVEL SECURITY;

-- Profiles
CREATE POLICY "Users can view own profile" ON public.profiles FOR SELECT USING (auth.uid() = id);
CREATE POLICY "Users can update own profile" ON public.profiles FOR UPDATE USING (auth.uid() = id);

-- Knowledge Bases
CREATE POLICY "Users manage own knowledge bases" ON public.knowledge_bases
    FOR ALL USING (auth.uid() = user_id) WITH CHECK (auth.uid() = user_id);

-- Documents
CREATE POLICY "Users manage own documents" ON public.documents
    FOR ALL USING (auth.uid() = user_id) WITH CHECK (auth.uid() = user_id);

-- Document Chunks
CREATE POLICY "Users manage own chunks" ON public.document_chunks
    FOR ALL USING (auth.uid() = user_id) WITH CHECK (auth.uid() = user_id);

-- Conversations
CREATE POLICY "Users manage own conversations" ON public.conversations
    FOR ALL USING (auth.uid() = user_id) WITH CHECK (auth.uid() = user_id);

-- Messages
CREATE POLICY "Users manage own messages" ON public.messages
    FOR ALL USING (auth.uid() = user_id) WITH CHECK (auth.uid() = user_id);

-- Evaluation Datasets
CREATE POLICY "Users manage own eval datasets" ON public.evaluation_datasets
    FOR ALL USING (auth.uid() = user_id) WITH CHECK (auth.uid() = user_id);

-- Evaluation Runs
CREATE POLICY "Users manage own eval runs" ON public.evaluation_runs
    FOR ALL USING (auth.uid() = user_id) WITH CHECK (auth.uid() = user_id);

-- User Settings
CREATE POLICY "Users manage own settings" ON public.user_settings
    FOR ALL USING (auth.uid() = user_id) WITH CHECK (auth.uid() = user_id);

-- Query Analytics
CREATE POLICY "Users view own analytics" ON public.query_analytics
    FOR ALL USING (auth.uid() = user_id) WITH CHECK (auth.uid() = user_id);

-- ==============================================================================
-- SECURE POSTGRESQL FUNCTIONS FOR VECTOR & KEYWORD SEARCH
-- ==============================================================================

CREATE OR REPLACE FUNCTION public.match_document_chunks(
    query_embedding vector(384),
    p_knowledge_base_id UUID,
    p_user_id UUID,
    match_count INTEGER DEFAULT 20
)
RETURNS TABLE (
    id UUID,
    document_id UUID,
    knowledge_base_id UUID,
    content TEXT,
    chunk_index INTEGER,
    page_number INTEGER,
    source_url TEXT,
    metadata JSONB,
    filename TEXT,
    similarity DOUBLE PRECISION
)
LANGUAGE plpgsql
SECURITY DEFINER
AS $$
BEGIN
    RETURN QUERY
    SELECT
        dc.id,
        dc.document_id,
        dc.knowledge_base_id,
        dc.content,
        dc.chunk_index,
        dc.page_number,
        dc.source_url,
        dc.metadata,
        d.filename,
        1 - (dc.embedding <=> query_embedding) AS similarity
    FROM public.document_chunks dc
    JOIN public.documents d ON d.id = dc.document_id
    WHERE dc.knowledge_base_id = p_knowledge_base_id
      AND dc.user_id = p_user_id
      AND d.status = 'indexed'
      AND dc.embedding IS NOT NULL
    ORDER BY dc.embedding <=> query_embedding
    LIMIT match_count;
END;
$$;

CREATE OR REPLACE FUNCTION public.keyword_search_chunks(
    query_text TEXT,
    p_knowledge_base_id UUID,
    p_user_id UUID,
    match_count INTEGER DEFAULT 20
)
RETURNS TABLE (
    id UUID,
    document_id UUID,
    knowledge_base_id UUID,
    content TEXT,
    chunk_index INTEGER,
    page_number INTEGER,
    source_url TEXT,
    metadata JSONB,
    filename TEXT,
    rank DOUBLE PRECISION
)
LANGUAGE plpgsql
SECURITY DEFINER
AS $$
DECLARE
    tsq tsquery;
BEGIN
    tsq := websearch_to_tsquery('english', query_text);
    RETURN QUERY
    SELECT
        dc.id,
        dc.document_id,
        dc.knowledge_base_id,
        dc.content,
        dc.chunk_index,
        dc.page_number,
        dc.source_url,
        dc.metadata,
        d.filename,
        ts_rank_cd(dc.fts_vector, tsq)::DOUBLE PRECISION AS rank
    FROM public.document_chunks dc
    JOIN public.documents d ON d.id = dc.document_id
    WHERE dc.knowledge_base_id = p_knowledge_base_id
      AND dc.user_id = p_user_id
      AND d.status = 'indexed'
      AND dc.fts_vector @@ tsq
    ORDER BY rank DESC
    LIMIT match_count;
END;
$$;

-- ==============================================================================
-- SUPABASE STORAGE BUCKET & POLICIES
-- ==============================================================================
INSERT INTO storage.buckets (id, name, public)
VALUES ('knowledge-documents', 'knowledge-documents', false)
ON CONFLICT (id) DO NOTHING;

CREATE POLICY "Users can upload own documents" ON storage.objects
    FOR INSERT TO authenticated
    WITH CHECK (bucket_id = 'knowledge-documents' AND (storage.foldername(name))[1] = auth.uid()::text);

CREATE POLICY "Users can read own documents" ON storage.objects
    FOR SELECT TO authenticated
    USING (bucket_id = 'knowledge-documents' AND (storage.foldername(name))[1] = auth.uid()::text);

CREATE POLICY "Users can delete own documents" ON storage.objects
    FOR DELETE TO authenticated
    USING (bucket_id = 'knowledge-documents' AND (storage.foldername(name))[1] = auth.uid()::text);
