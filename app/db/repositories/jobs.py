import uuid
from datetime import UTC, datetime

from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import IngestJob, JobStatus


class JobRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get(self, job_id: uuid.UUID) -> IngestJob | None:
        return await self.session.get(IngestJob, job_id)

    async def create(self, document_id: uuid.UUID) -> IngestJob:
        job = IngestJob(document_id=document_id, status=JobStatus.QUEUED)
        self.session.add(job)
        await self.session.flush()
        return job

    async def mark_running(self, job: IngestJob) -> None:
        job.status = JobStatus.RUNNING
        job.attempt += 1
        job.started_at = datetime.now(UTC)
        await self.session.flush()

    async def mark_succeeded(self, job: IngestJob) -> None:
        job.status = JobStatus.SUCCEEDED
        job.error = None
        job.finished_at = datetime.now(UTC)
        await self.session.flush()

    async def mark_failed(self, job: IngestJob, error: str) -> None:
        job.status = JobStatus.FAILED
        job.error = error[:2000]
        job.finished_at = datetime.now(UTC)
        await self.session.flush()
