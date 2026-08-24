import uuid
from typing import Any

from arq.connections import RedisSettings

from app.core.config import settings
from app.core.logging import configure_logging, get_logger
from app.db.session import dispose_engine, get_session_factory
from app.services.ingestion import IngestionService

logger = get_logger(__name__)


async def index_document(ctx: dict[str, Any], job_id: str) -> int:
    factory = get_session_factory()
    async with factory() as session:
        service = IngestionService(session)
        try:
            count = await service.process(uuid.UUID(job_id))
            await session.commit()
            return count
        except Exception:
            await session.commit()
            raise


async def startup(ctx: dict[str, Any]) -> None:
    configure_logging()
    logger.info("worker.startup", provider=settings.embedding_provider)


async def shutdown(ctx: dict[str, Any]) -> None:
    await dispose_engine()
    logger.info("worker.shutdown")


class WorkerSettings:
    functions = [index_document]
    on_startup = startup
    on_shutdown = shutdown
    redis_settings = RedisSettings.from_dsn(settings.redis_url)
    max_jobs = 2
    job_timeout = 1800
    keep_result = 3600
