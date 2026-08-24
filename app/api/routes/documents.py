import uuid

from fastapi import APIRouter, File, Form, Query, Response, UploadFile, status

from app.api.deps import SessionDep
from app.core.config import settings
from app.core.errors import (
    DocumentNotFound,
    EmptyDocument,
    not_found,
    payload_too_large,
    unprocessable,
    unsupported_media,
)
from app.db.repositories import ChunkRepository, DocumentRepository
from app.schemas.common import Page
from app.schemas.documents import (
    ChunkRead,
    DocumentDetail,
    DocumentList,
    DocumentRead,
    UploadAccepted,
)
from app.services.ingestion import IngestionService
from app.worker.queue import get_queue

router = APIRouter(prefix="/documents", tags=["documents"])


@router.post("", response_model=UploadAccepted, status_code=status.HTTP_202_ACCEPTED)
async def upload_document(
    session: SessionDep,
    response: Response,
    file: UploadFile = File(...),
    title: str | None = Form(default=None),
) -> UploadAccepted:
    payload = await file.read()
    if len(payload) > settings.max_upload_bytes:
        raise payload_too_large(f"file exceeds {settings.max_upload_bytes} bytes")

    service = IngestionService(session)
    try:
        submission = await service.submit(
            payload=payload,
            filename=file.filename or "upload.bin",
            declared_mime=file.content_type,
            title=title,
        )
    except ValueError as exc:
        raise unsupported_media(str(exc)) from exc
    except EmptyDocument as exc:
        raise unprocessable(str(exc)) from exc

    if submission.duplicate:
        response.status_code = status.HTTP_200_OK
        return UploadAccepted(
            document_id=submission.document.id,
            job_id=None,
            status=submission.document.status,
            duplicate=True,
            chunk_count=submission.document.chunk_count,
        )

    if submission.job_id is None:
        raise unprocessable("ingest job was not created")

    if settings.ingest_mode == "sync":
        await session.flush()
        chunk_count = await service.process(submission.job_id)
        return UploadAccepted(
            document_id=submission.document.id,
            job_id=submission.job_id,
            status=submission.document.status,
            duplicate=False,
            chunk_count=chunk_count,
        )

    await session.commit()
    queue = await get_queue()
    await queue.enqueue_job("index_document", str(submission.job_id))
    return UploadAccepted(
        document_id=submission.document.id,
        job_id=submission.job_id,
        status=submission.document.status,
        duplicate=False,
    )


@router.get("", response_model=DocumentList)
async def list_documents(
    session: SessionDep,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> DocumentList:
    rows, total = await DocumentRepository(session).list(limit=limit, offset=offset)
    return DocumentList(
        items=[DocumentRead.model_validate(row) for row in rows],
        page=Page(total=total, limit=limit, offset=offset),
    )


@router.get("/{document_id}", response_model=DocumentDetail)
async def get_document(
    document_id: uuid.UUID,
    session: SessionDep,
    with_chunks: bool = Query(default=False),
) -> DocumentDetail:
    document = await DocumentRepository(session).get(document_id)
    if document is None:
        raise not_found(f"document {document_id} not found")
    chunks: list[ChunkRead] = []
    if with_chunks:
        rows = await ChunkRepository(session).list_for_document(document_id)
        chunks = [ChunkRead.model_validate(row) for row in rows]
    return DocumentDetail(**DocumentRead.model_validate(document).model_dump(), chunks=chunks)


@router.delete("/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_document(document_id: uuid.UUID, session: SessionDep) -> Response:
    try:
        await IngestionService(session).delete(document_id)
    except DocumentNotFound as exc:
        raise not_found(str(exc)) from exc
    return Response(status_code=status.HTTP_204_NO_CONTENT)
