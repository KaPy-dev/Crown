import hashlib
import uuid
from dataclasses import dataclass
from pathlib import Path

from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.embeddings import get_embedder
from app.adapters.parsers import parse, resolve_mime
from app.core.config import settings
from app.core.errors import DocumentNotFound, EmptyDocument
from app.core.logging import get_logger
from app.db.models import Chunk, Document, DocumentStatus
from app.db.repositories import ChunkRepository, DocumentRepository, JobRepository
from app.services.chunking import chunk_text

logger = get_logger(__name__)


@dataclass(slots=True)
class IngestSubmission:
    document: Document
    job_id: uuid.UUID | None
    duplicate: bool


class IngestionService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.documents = DocumentRepository(session)
        self.chunks = ChunkRepository(session)
        self.jobs = JobRepository(session)
        self.embedder = get_embedder()

    def _storage_path(self, content_hash: str, mime: str) -> Path:
        suffix = {
            "application/pdf": ".pdf",
            "text/markdown": ".md",
            "text/plain": ".txt",
        }.get(mime, ".docx" if mime.endswith("wordprocessingml.document") else ".bin")
        return settings.storage_dir / f"{content_hash}{suffix}"

    async def submit(
        self, payload: bytes, filename: str, declared_mime: str | None, title: str | None
    ) -> IngestSubmission:
        if not payload:
            raise EmptyDocument("uploaded file is empty")

        mime = resolve_mime(filename, declared_mime)
        content_hash = hashlib.sha256(payload).hexdigest()

        existing = await self.documents.get_by_hash(content_hash)
        if existing is not None:
            return IngestSubmission(document=existing, job_id=None, duplicate=True)

        settings.storage_dir.mkdir(parents=True, exist_ok=True)
        path = self._storage_path(content_hash, mime)
        path.write_bytes(payload)

        document = Document(
            title=title or Path(filename).stem,
            filename=filename,
            mime=mime,
            content_hash=content_hash,
            size_bytes=len(payload),
            status=DocumentStatus.PENDING,
            meta={"storage_path": str(path)},
        )
        await self.documents.add(document)
        job = await self.jobs.create(document.id)
        return IngestSubmission(document=document, job_id=job.id, duplicate=False)

    async def process(self, job_id: uuid.UUID) -> int:
        job = await self.jobs.get(job_id)
        if job is None:
            raise DocumentNotFound(str(job_id))
        document = await self.documents.get(job.document_id)
        if document is None:
            raise DocumentNotFound(str(job.document_id))

        await self.jobs.mark_running(job)
        await self.documents.set_status(document, DocumentStatus.PARSING)

        try:
            path = Path(str(document.meta.get("storage_path", "")))
            payload = path.read_bytes()
            parsed = parse(payload, document.mime)
            if not parsed.text.strip():
                raise EmptyDocument("document produced no text")

            pieces = chunk_text(
                parsed.text,
                max_chars=settings.chunk_max_chars,
                overlap_chars=settings.chunk_overlap_chars,
                min_chars=settings.chunk_min_chars,
            )
            if not pieces:
                raise EmptyDocument("document produced no chunks")

            await self.documents.set_status(document, DocumentStatus.INDEXING)
            await self.chunks.delete_for_document(document.id)

            vectors = await self.embedder.embed_passages(
                [
                    f"{piece.heading_path}\n{piece.text}" if piece.heading_path else piece.text
                    for piece in pieces
                ]
            )
            rows = [
                Chunk(
                    document_id=document.id,
                    ord=piece.ord,
                    text=piece.text,
                    heading_path=piece.heading_path,
                    char_start=piece.char_start,
                    char_end=piece.char_end,
                    token_estimate=piece.token_estimate,
                    embedding=vector,
                )
                for piece, vector in zip(pieces, vectors, strict=True)
            ]
            await self.chunks.bulk_insert(rows)

            document.chunk_count = len(rows)
            document.meta = {
                **document.meta,
                **{key: str(value) for key, value in parsed.meta.items()},
                "chars": str(len(parsed.text)),
                "embedding_model": (
                    settings.embedding_model if settings.embedding_provider != "stub" else "stub"
                ),
            }
            await self.documents.set_status(document, DocumentStatus.INDEXED)
            await self.jobs.mark_succeeded(job)
            logger.info("ingest.indexed", document_id=str(document.id), chunks=len(rows))
            return len(rows)
        except Exception as exc:
            await self.documents.set_status(document, DocumentStatus.FAILED, error=str(exc))
            await self.jobs.mark_failed(job, str(exc))
            logger.error("ingest.failed", document_id=str(document.id), error=str(exc))
            raise

    async def delete(self, document_id: uuid.UUID) -> None:
        document = await self.documents.get(document_id)
        if document is None:
            raise DocumentNotFound(str(document_id))
        path = Path(str(document.meta.get("storage_path", "")))
        await self.documents.delete(document)
        if path.is_file():
            path.unlink(missing_ok=True)
