import time
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager

import structlog
from fastapi import FastAPI, Request, Response
from fastapi.responses import JSONResponse

from app.adapters.embeddings import get_embedder
from app.api.routes import api_router
from app.core.config import settings
from app.core.errors import DomainError
from app.core.logging import configure_logging, get_logger
from app.db.session import dispose_engine
from app.worker.queue import close_queue

logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    configure_logging()
    settings.storage_dir.mkdir(parents=True, exist_ok=True)
    await get_embedder().warmup()
    logger.info(
        "app.startup",
        embedding_provider=settings.embedding_provider,
        embedding_model=settings.embedding_model,
        llm_provider=settings.llm_provider,
        ingest_mode=settings.ingest_mode,
    )
    yield
    await close_queue()
    await dispose_engine()
    logger.info("app.shutdown")


app = FastAPI(
    title="Tender RAG",
    description="Hybrid retrieval-augmented question answering over an internal knowledge base",
    version="1.0.0",
    lifespan=lifespan,
)


@app.middleware("http")
async def request_context(
    request: Request, call_next: Callable[[Request], Awaitable[Response]]
) -> Response:
    request_id = request.headers.get("x-request-id", str(uuid.uuid4()))
    structlog.contextvars.clear_contextvars()
    structlog.contextvars.bind_contextvars(request_id=request_id, path=request.url.path)
    started = time.perf_counter()
    response = await call_next(request)
    elapsed = int((time.perf_counter() - started) * 1000)
    response.headers["x-request-id"] = request_id
    logger.info(
        "http.request",
        method=request.method,
        status_code=response.status_code,
        elapsed_ms=elapsed,
    )
    return response


@app.exception_handler(DomainError)
async def domain_error_handler(request: Request, exc: DomainError) -> JSONResponse:
    return JSONResponse(status_code=400, content={"detail": str(exc)})


app.include_router(api_router)
