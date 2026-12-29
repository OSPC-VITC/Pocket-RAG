"""Application container wiring settings, services and pipelines."""

from __future__ import annotations

from typing import Any

from fastapi import Request

from app.chunking.chunking_service import ChunkingService
from app.config import Settings
from app.embeddings.embedding_service import EmbeddingService
from app.embeddings.providers import create_embedding_provider
from app.embeddings.providers.base import EmbeddingProvider
from app.evaluation.evaluation_service import EvaluationService
from app.generation.generation_service import GenerationService
from app.generation.providers.base import LLMProvider
from app.generation.providers.groq_provider import GroqProvider
from app.guardrails.context_guard import ContextGuard
from app.guardrails.input_guard import InputGuard
from app.guardrails.intent_guard import IntentGuard
from app.guardrails.keyword_guard import KeywordGuard
from app.guardrails.output_guard import OutputGuard
from app.guardrails.system_guard import SystemGuard
from app.ingestion.validation.file_validation import FileValidator
from app.observability.monitoring.metrics import MetricsRegistry
from app.pipeline.ingestion_pipeline import IngestionPipeline
from app.pipeline.rag_pipeline import RAGPipeline
from app.reranking.providers.base import RerankerProvider
from app.reranking.reranker_service import RerankerService
from app.retrieval.bm25.bm25_index import BM25Index
from app.retrieval.bm25.json_bm25_index import JsonFileBM25Index
from app.retrieval.retrieval_service import RetrievalService
from app.storage.file_storage import FileStorage
from app.storage.metadata_storage import MetadataStorage
from app.vector_store.factory import create_vector_store
from app.vector_store.interfaces.vector_store import VectorStore


class AppContainer:
    """Holds long-lived services for one application instance.

    Overrides allow tests to inject deterministic embedding, reranking, LLM or
    vector-store implementations without changing production wiring.
    """

    def __init__(
        self,
        *,
        settings: Settings,
        metrics: MetricsRegistry,
        metadata_storage: MetadataStorage,
        file_storage: FileStorage,
        embedding_provider: EmbeddingProvider,
        embedding_service: EmbeddingService,
        vector_store: VectorStore,
        bm25_index: BM25Index,
        reranker_service: RerankerService,
        retrieval_service: RetrievalService,
        llm_provider: LLMProvider,
        generation_service: GenerationService,
        input_guard: InputGuard,
        intent_guard: IntentGuard,
        keyword_guard: KeywordGuard,
        system_guard: SystemGuard,
        context_guard: ContextGuard,
        output_guard: OutputGuard,
        ingestion_pipeline: IngestionPipeline,
        rag_pipeline: RAGPipeline,
        evaluation_service: EvaluationService,
        llm_overridden: bool = False,
    ) -> None:
        self.settings = settings
        self.metrics = metrics
        self.metadata_storage = metadata_storage
        self.file_storage = file_storage
        self.embedding_provider = embedding_provider
        self.embedding_service = embedding_service
        self.vector_store = vector_store
        self.bm25_index = bm25_index
        self.reranker_service = reranker_service
        self.retrieval_service = retrieval_service
        self.llm_provider = llm_provider
        self.generation_service = generation_service
        self.input_guard = input_guard
        self.intent_guard = intent_guard
        self.keyword_guard = keyword_guard
        self.system_guard = system_guard
        self.context_guard = context_guard
        self.output_guard = output_guard
        self.ingestion_pipeline = ingestion_pipeline
        self.rag_pipeline = rag_pipeline
        self.evaluation_service = evaluation_service
        self.llm_overridden = llm_overridden

    @property
    def llm_configured(self) -> bool:
        """Whether answer generation has the credentials/implementation it needs."""
        return bool(self.llm_provider.configured) or self.llm_overridden

    @classmethod
    def build(
        cls,
        settings: Settings,
        *,
        embedding_provider: EmbeddingProvider | None = None,
        reranker_provider: RerankerProvider | None = None,
        llm_provider: LLMProvider | None = None,
        vector_store: VectorStore | None = None,
        bm25_index: BM25Index | None = None,
        metrics: MetricsRegistry | None = None,
    ) -> AppContainer:
        """Build all services from settings and initialize persistent stores."""
        registry = metrics or MetricsRegistry()

        metadata_storage = MetadataStorage(settings.metadata_storage_path)
        file_storage = FileStorage(settings.file_storage_path)
        validator = FileValidator(settings)

        embedding = embedding_provider or create_embedding_provider(settings)
        embedding_service = EmbeddingService(
            embedding,
            expected_dimension=settings.embedding_dimension,
            batch_size=settings.embedding_batch_size,
        )

        store = vector_store or create_vector_store(settings)
        store.ensure_collection()

        lexical_index = bm25_index or JsonFileBM25Index(
            settings.bm25_index_path,
            tokenization=settings.bm25_tokenization,
            k1=settings.bm25_k1,
            b=settings.bm25_b,
            variant=settings.bm25_variant,
        )

        reranker_service = RerankerService.from_settings(
            settings, provider=reranker_provider, metrics=registry
        )
        retrieval_service = RetrievalService.from_settings(
            settings,
            embedding_service=embedding_service,
            vector_store=store,
            bm25_index=lexical_index,
            reranker_service=reranker_service,
            metrics=registry,
        )

        llm_overridden = llm_provider is not None
        if llm_provider is not None:
            generation_provider: LLMProvider = llm_provider
        else:
            generation_provider = GroqProvider(
                api_key=settings.groq_api_key.get_secret_value(),
                model=settings.groq_model,
                temperature=settings.groq_temperature,
                max_tokens=settings.groq_max_tokens,
                timeout=settings.groq_timeout,
                max_retries=settings.groq_max_retries,
                retry_backoff_seconds=settings.groq_retry_backoff_seconds,
                structured_output=settings.groq_structured_output,
            )
        generation_service = GenerationService(generation_provider)

        system_guard = SystemGuard()
        input_guard = InputGuard.from_settings(settings)
        intent_guard = IntentGuard()
        keyword_guard = KeywordGuard.from_settings(settings)
        context_guard = ContextGuard.from_settings(settings, system_guard=system_guard)
        output_guard = OutputGuard(enabled=settings.output_guard_enabled)

        ingestion_pipeline = IngestionPipeline(
            settings=settings,
            metadata_storage=metadata_storage,
            file_storage=file_storage,
            chunking_service=ChunkingService.from_settings(settings),
            embedding_service=embedding_service,
            vector_store=store,
            bm25_index=lexical_index,
            file_validator=validator,
            metrics=registry,
        )
        rag_pipeline = RAGPipeline(
            settings=settings,
            retrieval_service=retrieval_service,
            input_guard=input_guard,
            intent_guard=intent_guard,
            keyword_guard=keyword_guard,
            context_guard=context_guard,
            generation_service=generation_service,
            output_guard=output_guard,
            metrics=registry,
        )
        evaluation_service = EvaluationService(settings, retrieval_service)

        return cls(
            settings=settings,
            metrics=registry,
            metadata_storage=metadata_storage,
            file_storage=file_storage,
            embedding_provider=embedding,
            embedding_service=embedding_service,
            vector_store=store,
            bm25_index=lexical_index,
            reranker_service=reranker_service,
            retrieval_service=retrieval_service,
            llm_provider=generation_provider,
            generation_service=generation_service,
            input_guard=input_guard,
            intent_guard=intent_guard,
            keyword_guard=keyword_guard,
            system_guard=system_guard,
            context_guard=context_guard,
            output_guard=output_guard,
            ingestion_pipeline=ingestion_pipeline,
            rag_pipeline=rag_pipeline,
            evaluation_service=evaluation_service,
            llm_overridden=llm_overridden,
        )

    def close(self) -> None:
        """Release resources owned by the container."""
        self.generation_service.close()
        close_store: Any = getattr(self.vector_store, "close", None)
        if callable(close_store):
            try:
                close_store()
            except Exception:
                pass


def get_container(request: Request) -> AppContainer:
    """FastAPI dependency returning the active application container."""
    container = getattr(request.app.state, "container", None)
    if container is None:  # pragma: no cover - defensive; lifespan always sets it
        raise RuntimeError("Application container is not initialized.")
    return container
