"""Vector store provider factory."""

from __future__ import annotations

from app.config import Settings
from app.utils.errors import ConfigurationError
from app.vector_store.interfaces.vector_store import VectorStore
from app.vector_store.providers.chroma_store import ChromaVectorStore
from app.vector_store.providers.pgvector_store import PgVectorStore


def create_vector_store(settings: Settings) -> VectorStore:
    """Create the configured vector store provider.

    Switching providers is a configuration change; the retrieval pipeline
    only talks to the :class:`VectorStore` interface.
    """
    provider = settings.vector_store_provider.strip().lower()
    if provider == "chroma":
        return ChromaVectorStore(
            persist_directory=settings.chroma_persist_directory,
            collection_name=settings.chroma_collection_name,
            embedding_model=settings.embedding_model,
            embedding_dimension=settings.embedding_dimension,
        )
    if provider == "pgvector":
        return PgVectorStore(
            host=settings.supabase_db_host,
            port=settings.supabase_db_port,
            dbname=settings.supabase_db_name,
            user=settings.supabase_db_user,
            password=settings.supabase_db_password.get_secret_value(),
            collection_name=settings.pgvector_collection_name,
            embedding_model=settings.embedding_model,
            embedding_dimension=settings.embedding_dimension,
        )
    raise ConfigurationError(
        f"Unsupported VECTOR_STORE_PROVIDER '{settings.vector_store_provider}'. Use 'chroma' or 'pgvector'."
    )
