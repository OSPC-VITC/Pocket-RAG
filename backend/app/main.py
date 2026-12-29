"""FastAPI application factory for the Pocket-RAG backend."""

from __future__ import annotations

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app import __version__
from app.api.error_handlers import register_exception_handlers
from app.api.middleware import (
    InMemoryRateLimiter,
    RateLimitMiddleware,
    RequestContextMiddleware,
    SecurityHeadersMiddleware,
)
from app.api.routes import chat, config, documents, evaluation, health, ingestion, retrieval
from app.config import Settings
from app.dependencies import AppContainer
from app.lifespan import lifespan

API_DESCRIPTION = (
    "Stateless retrieval-augmented generation backend: document ingestion and preprocessing, "
    "hybrid retrieval (semantic + persistent BM25 with RRF), cross-encoder reranking, "
    "retrieval evaluation, grounded generation with guardrails and observability. "
    "No conversation history is stored."
)

OPENAPI_TAGS = [
    {"name": "health", "description": "Liveness and readiness probes."},
    {"name": "config", "description": "Public client limits and capabilities."},
    {"name": "ingestion", "description": "Single and batch document ingestion."},
    {"name": "documents", "description": "Document metadata, deletion and reindexing."},
    {"name": "retrieval", "description": "Semantic, BM25 and hybrid retrieval with optional reranking."},
    {"name": "chat", "description": "Stateless grounded question answering with citations."},
    {"name": "evaluation", "description": "Retrieval evaluation metrics (MRR, Precision, Recall, NDCG)."},
]


def create_app(
    settings: Settings | None = None,
    container: AppContainer | None = None,
) -> FastAPI:
    """Create a configured FastAPI application.

    Tests may pass explicit settings and/or a pre-built container injection.
    The container is otherwise built during lifespan startup.
    """
    if settings is not None:
        resolved_settings = settings
    elif container is not None:
        resolved_settings = container.settings
    else:
        resolved_settings = Settings()

    app = FastAPI(
        title=resolved_settings.app_name,
        version=__version__,
        description=API_DESCRIPTION,
        openapi_tags=OPENAPI_TAGS,
        docs_url="/docs",
        redoc_url="/redoc",
        openapi_url="/openapi.json",
        lifespan=lifespan,
    )
    app.state.settings = resolved_settings
    app.state.container_override = container
    app.state.container = None

    limiter = InMemoryRateLimiter(resolved_settings.rate_limit_per_minute)
    app.state.rate_limiter = limiter

    register_exception_handlers(app)

    app.include_router(health.router)
    prefix = resolved_settings.api_v1_prefix
    for router in (
        config.router,
        ingestion.router,
        documents.router,
        retrieval.router,
        chat.router,
        evaluation.router,
    ):
        app.include_router(router, prefix=prefix)

    # Starlette executes the last-added middleware first:
    # CORS -> SecurityHeaders -> RequestContext -> RateLimit -> ExceptionMiddleware.
    app.add_middleware(RateLimitMiddleware, limiter=limiter, prefix=prefix or "/api")
    app.add_middleware(
        RequestContextMiddleware, max_body_bytes=resolved_settings.max_request_body_bytes
    )
    app.add_middleware(
        SecurityHeadersMiddleware, production=resolved_settings.is_production
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=resolved_settings.cors_origins,
        allow_credentials=False,
        allow_methods=["GET", "POST", "DELETE", "OPTIONS"],
        allow_headers=["Accept", "Authorization", "Content-Type", "X-Request-ID"],
        expose_headers=["X-Request-ID"],
    )
    return app


app = create_app()
