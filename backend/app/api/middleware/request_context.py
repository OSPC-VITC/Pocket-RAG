"""Request id propagation, structured access logging and body-size guard."""

from __future__ import annotations

import math
import re
import time

from starlette.datastructures import MutableHeaders
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.api.error_handlers import build_error_body
from app.observability.logging.context import reset_request_id, set_request_id
from app.observability.logging.logger import get_logger
from app.utils.identifiers import new_request_id

logger = get_logger(__name__)

_REQUEST_ID_RE = re.compile(r"^[A-Za-z0-9._-]{8,64}$")


def _resolve_request_id(header_value: str | None) -> str:
    if header_value and _REQUEST_ID_RE.match(header_value):
        return header_value
    return new_request_id()


class RequestContextMiddleware:
    """Pure ASGI middleware for request ids, access logs and Content-Length checks."""

    def __init__(self, app: ASGIApp, *, max_body_bytes: int) -> None:
        self.app = app
        self.max_body_bytes = max_body_bytes

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        headers = dict(scope.get("headers") or [])
        raw_request_id = headers.get(b"x-request-id")
        incoming = raw_request_id.decode("latin-1", errors="ignore") if raw_request_id else None
        request_id = _resolve_request_id(incoming)
        state = scope.setdefault("state", {})
        state["request_id"] = request_id
        token = set_request_id(request_id)
        started = time.perf_counter()
        status_code: int | None = None
        method = str(scope.get("method", ""))
        path = str(scope.get("path", ""))

        async def send_wrapper(message: Message) -> None:
            nonlocal status_code
            if message["type"] == "http.response.start":
                status_code = int(message["status"])
                MutableHeaders(scope=message)["X-Request-ID"] = request_id
            await send(message)

        try:
            oversize = False
            raw_length = headers.get(b"content-length")
            if raw_length:
                try:
                    if int(raw_length) > self.max_body_bytes:
                        oversize = True
                except ValueError:
                    oversize = False
            if oversize:
                limit_mb = math.ceil(self.max_body_bytes / (1024 * 1024))
                response = JSONResponse(
                    status_code=413,
                    content=build_error_body(
                        "request_too_large",
                        f"Request body exceeds the {limit_mb} MB limit.",
                        request_id=request_id,
                    ),
                )
                await response(scope, receive, send_wrapper)
            else:
                try:
                    await self.app(scope, receive, send_wrapper)
                except Exception as exc:
                    logger.error(
                        "api.unhandled_error",
                        extra={"error_type": type(exc).__name__},
                        exc_info=exc,
                    )
                    response = JSONResponse(
                        status_code=500,
                        content=build_error_body(
                            "internal_error",
                            "An unexpected error occurred.",
                            request_id=request_id,
                        ),
                    )
                    await response(scope, receive, send_wrapper)
        finally:
            duration_ms = round((time.perf_counter() - started) * 1000, 3)
            logger.info(
                "http.request_completed",
                extra={
                    "method": method,
                    "path": path,
                    "status_code": status_code,
                    "duration_ms": duration_ms,
                },
            )
            reset_request_id(token)
