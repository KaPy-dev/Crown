import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.db.models import DocumentStatus, JobStatus
from app.schemas.common import Page


class DocumentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    title: str
    filename: str
    mime: str
    status: DocumentStatus
    content_hash: str
    size_bytes: int
    chunk_count: int
    error: str | None
    meta: dict
    created_at: datetime
    updated_at: datetime


class ChunkRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    ord: int
    heading_path: str
    char_start: int
    char_end: int
    token_estimate: int
    text: str


class DocumentDetail(DocumentRead):
    chunks: list[ChunkRead] = Field(default_factory=list)


class DocumentList(BaseModel):
    items: list[DocumentRead]
    page: Page


class UploadAccepted(BaseModel):
    document_id: uuid.UUID
    job_id: uuid.UUID | None
    status: DocumentStatus
    duplicate: bool
    chunk_count: int = 0


class JobRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    document_id: uuid.UUID
    status: JobStatus
    attempt: int
    error: str | None
    started_at: datetime | None
    finished_at: datetime | None
