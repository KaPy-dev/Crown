from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import QueryLog


class QueryLogRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def add(self, entry: QueryLog) -> QueryLog:
        self.session.add(entry)
        await self.session.flush()
        return entry
