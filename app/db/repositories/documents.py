import uuid

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Document, DocumentStatus


class DocumentRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get(self, document_id: uuid.UUID) -> Document | None:
        return await self.session.get(Document, document_id)

    async def get_by_hash(self, content_hash: str) -> Document | None:
        statement = select(Document).where(Document.content_hash == content_hash)
        return (await self.session.execute(statement)).scalar_one_or_none()

    async def list(self, limit: int, offset: int) -> tuple[list[Document], int]:
        total = (
            await self.session.execute(select(func.count()).select_from(Document))
        ).scalar_one()
        statement = (
            select(Document).order_by(Document.created_at.desc()).limit(limit).offset(offset)
        )
        rows = list((await self.session.execute(statement)).scalars().all())
        return rows, int(total)

    async def add(self, document: Document) -> Document:
        self.session.add(document)
        await self.session.flush()
        return document

    async def set_status(
        self, document: Document, status: DocumentStatus, error: str | None = None
    ) -> None:
        document.status = status
        document.error = error
        await self.session.flush()

    async def delete(self, document: Document) -> None:
        await self.session.delete(document)
        await self.session.flush()
