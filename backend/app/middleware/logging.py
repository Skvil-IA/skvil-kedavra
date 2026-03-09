"""Structured JSON logging middleware — request_id, method, path, status, latency."""

import json
import logging
import time
import uuid

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response

logger = logging.getLogger("skvil-kedavra.access")


class RequestLoggingMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next) -> Response:
        request_id = uuid.uuid4().hex[:16]
        request.state.request_id = request_id

        start = time.monotonic()
        try:
            response = await call_next(request)
        except Exception:
            latency_ms = round((time.monotonic() - start) * 1000, 1)
            logger.error(
                json.dumps(
                    {
                        "request_id": request_id,
                        "method": request.method,
                        "path": request.url.path,
                        "status": 500,
                        "latency_ms": latency_ms,
                    }
                )
            )
            raise

        latency_ms = round((time.monotonic() - start) * 1000, 1)
        level = logging.WARNING if response.status_code >= 400 else logging.INFO
        logger.log(
            level,
            json.dumps(
                {
                    "request_id": request_id,
                    "method": request.method,
                    "path": request.url.path,
                    "status": response.status_code,
                    "latency_ms": latency_ms,
                }
            ),
        )

        response.headers["X-Request-ID"] = request_id
        return response
