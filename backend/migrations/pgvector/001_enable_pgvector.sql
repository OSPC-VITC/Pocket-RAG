-- Enable pgvector in the Supabase PostgreSQL database.
-- Run this in the Supabase SQL editor or with psql before starting the backend
-- with VECTOR_STORE_PROVIDER=pgvector. It requires elevation to create the
-- extension, which is available on Supabase projects.

CREATE EXTENSION IF NOT EXISTS vector;

-- Registry of indexed collections and the embedding model/dimension used.
CREATE TABLE IF NOT EXISTS rag_collections (
    name TEXT PRIMARY KEY,
    embedding_model TEXT NOT NULL,
    embedding_dimension INTEGER NOT NULL CHECK (embedding_dimension > 0),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Optional helper function for cosine similarity search is not required;
-- PgVectorStore creates one table per collection named "<collection>_chunks"
-- with columns: id, document_id, document, metadata JSONB, embedding vector(N).
