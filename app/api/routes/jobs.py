import uuid

from fastapi import APIRouter

from app.api.deps import SessionDep
from app.core.errors import not_found
from app.db.repositories import JobRepository
from app.schemas.documents import JobRead

router = APIRouter(prefix="/jobs", tags=["jobs"])


@router.get("/{job_id}", response_model=JobRead)
async def get_job(job_id: uuid.UUID, session: SessionDep) -> JobRead:
    job = await JobRepository(session).get(job_id)
    if job is None:
        raise not_found(f"job {job_id} not found")
    return JobRead.model_validate(job)
