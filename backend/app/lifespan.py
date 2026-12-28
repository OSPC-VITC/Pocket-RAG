"""FastAPI lifespan: logging, container startup and shutdown."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.dependencies import AppContainer
from app.observability.logging.logger import configure_logging, get_logger

logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Configure logging and initialize/close the application container."""
    settings = app.state.settings
    configure_logging(settings.log_level, json_logs=settings.log_json, secrets=settings.secret_values)

    override: AppContainer | None = getattr(app.state, "container_override", None)
    container = override if override is not None else AppContainer.build(settings)
    app.state.container = container
    logger.info(
        "app.started",
        extra={
            "app_name": settings.app_name,
            "app_env": settings.app_env,
            "vector_store_provider": container.vector_store.provider_name,
            "embedding_model": settings.embedding_model,
            "llm_provider": container.llm_provider.provider_name,
            "llm_configured": container.llm_configured,
        },
    )
    try:
        yield
    finally:
        container.close()
        app.state.container = None
        logger.info("app.stopped")
