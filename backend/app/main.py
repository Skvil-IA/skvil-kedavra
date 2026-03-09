"""FastAPI application factory."""

import logging
import sys
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .config import APP_TITLE, APP_VERSION
from .database import init_db
from .middleware.logging import RequestLoggingMiddleware
from .routers import (
    admin,
    badge,
    catalog,
    certified,
    crucible,
    health,
    keys,
    register,
    report,
    scan,
    seal,
    stats,
    verify,
)


def _configure_logging():
    """JSON-friendly logging to stdout for Docker/journald."""
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(logging.Formatter("%(message)s"))
    access_logger = logging.getLogger("skvil-kedavra.access")
    access_logger.setLevel(logging.INFO)
    if not access_logger.handlers:
        access_logger.addHandler(handler)
    access_logger.propagate = False


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Initialize database and logging on startup."""
    _configure_logging()
    init_db()
    yield


app = FastAPI(
    title=APP_TITLE,
    version=APP_VERSION,
    lifespan=lifespan,
    docs_url=None,
    redoc_url=None,
    openapi_url=None,
)

app.add_middleware(RequestLoggingMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["https://skvil.com", "http://localhost:4321"],
    allow_methods=["GET", "POST", "PATCH", "DELETE"],
    allow_headers=["X-Admin-Secret", "X-API-Key", "Content-Type"],
)

app.include_router(health.router)
app.include_router(stats.router)
app.include_router(register.router)
app.include_router(scan.router)
app.include_router(verify.router)
app.include_router(report.router)
app.include_router(keys.router)
app.include_router(admin.router)
app.include_router(crucible.router)
app.include_router(badge.router)
app.include_router(certified.router)
app.include_router(catalog.router)
app.include_router(seal.router)
