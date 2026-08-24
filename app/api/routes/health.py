from fastapi import APIRouter
from sqlalchemy import text

from app.adapters.llm import get_llm
from app.api.deps import SessionDep
from app.core.config import settings
from app.schemas.common import HealthResponse, ReadinessComponent, ReadinessResponse
from app.worker.queue import get_queue

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthResponse)
async def health() -> HealthResponse:
    return HealthResponse(status="ok", app=settings.app_name, version="1.0.0")


@router.get("/health/ready", response_model=ReadinessResponse)
async def ready(session: SessionDep) -> ReadinessResponse:
    components: list[ReadinessComponent] = []

    try:
        await session.execute(text("SELECT 1"))
        components.append(ReadinessComponent(name="postgres", ok=True))
    except Exception as exc:
        components.append(ReadinessComponent(name="postgres", ok=False, detail=str(exc)))

    try:
        await session.execute(text("SELECT extversion FROM pg_extension WHERE extname='vector'"))
        components.append(ReadinessComponent(name="pgvector", ok=True))
    except Exception as exc:
        components.append(ReadinessComponent(name="pgvector", ok=False, detail=str(exc)))

    if settings.ingest_mode == "async":
        try:
            queue = await get_queue()
            await queue.ping()
            components.append(ReadinessComponent(name="redis", ok=True))
        except Exception as exc:
            components.append(ReadinessComponent(name="redis", ok=False, detail=str(exc)))

    llm = get_llm()
    llm_ok = await llm.health()
    components.append(
        ReadinessComponent(
            name=f"llm:{llm.name}", ok=llm_ok, detail=None if llm_ok else "provider unreachable"
        )
    )

    return ReadinessResponse(
        ready=all(component.ok for component in components), components=components
    )
