"""Consistent API error envelopes and exception handlers."""

from __future__ import annotations

from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.observability.logging.context import get_request_id
from app.observability.logging.logger import get_logger
from app.utils.errors import AppError

logger = get_logger(__name__)


def build_error_body(
    code: str,
    message: str,
    *,
    request_id: str | None = None,
    details: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Build the standard error envelope."""
    error: dict[str, Any] = {
        "code": code,
        "message": message,
        "request_id": request_id if request_id is not None else get_request_id(),
    }
    if details:
        error["details"] = details
    return {"error": error}


def error_response(
    status_code: int,
    code: str,
    message: str,
    *,
    request_id: str | None = None,
    details: dict[str, Any] | None = None,
    headers: dict[str, str] | None = None,
) -> JSONResponse:
    """Return a JSONResponse carrying the standard error envelope."""
    return JSONResponse(
        status_code=status_code,
        content=build_error_body(code, message, request_id=request_id, details=details),
        headers=headers,
    )


def _request_id_from(request: Request) -> str | None:
    return getattr(request.state, "request_id", None)


def _sanitized_validation_errors(exc: RequestValidationError) -> list[dict[str, Any]]:
    errors: list[dict[str, Any]] = []
    for error in exc.errors():
        errors.append(
            {
                "loc": [str(part) for part in error.get("loc", ())],
                "msg": str(error.get("msg", "Invalid value")),
                "type": str(error.get("type", "value_error")),
            }
        )
    return errors


def register_exception_handlers(app: FastAPI) -> None:
    """Attach handlers that never expose stack traces or internals."""

    @app.exception_handler(AppError)
    async def handle_app_error(request: Request, exc: AppError) -> JSONResponse:
        log_extra = {
            "error_code": exc.code,
            "status_code": exc.status_code,
            "error_type": type(exc).__name__,
        }
        if exc.status_code >= 500:
            logger.error("api.app_error", extra=log_extra)
        else:
            logger.info("api.app_error", extra=log_extra)
        return error_response(
            exc.status_code,
            exc.code,
            exc.message,
            request_id=_request_id_from(request),
            details=exc.details,
        )

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
        return error_response(
            422,
            "validation_error",
            "Request validation failed.",
            request_id=_request_id_from(request),
            details={"errors": _sanitized_validation_errors(exc)},
        )

    @app.exception_handler(StarletteHTTPException)
    async def handle_http_exception(request: Request, exc: StarletteHTTPException) -> JSONResponse:
        status_code = int(exc.status_code)
        if status_code == 404:
            code, message = "not_found", "The requested resource was not found."
        elif status_code == 405:
            code, message = "method_not_allowed", "Method not allowed."
        else:
            code, message = "http_error", "The request could not be completed."
        return error_response(
            status_code,
            code,
            message,
            request_id=_request_id_from(request),
            headers=dict(exc.headers) if exc.headers else None,
        )

    @app.exception_handler(Exception)
    async def handle_unexpected_error(request: Request, exc: Exception) -> JSONResponse:
        logger.error(
            "api.unhandled_error",
            extra={"error_type": type(exc).__name__},
            exc_info=exc,
        )
        return error_response(
            500,
            "internal_error",
            "An unexpected error occurred.",
            request_id=_request_id_from(request),
        )
