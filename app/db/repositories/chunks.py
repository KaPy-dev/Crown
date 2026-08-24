import uuid
from dataclasses import dataclass

from sqlalchemy import delete, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Chunk


@dataclass(slots=True)
class RetrievedChunk:
    chunk_id: uuid.UUID
    document_id: uuid.UUID
    document_title: str
    ord: int
    text: str
    heading_path: str
    similarity: float | None = None
    fts_score: float | None = None
    vector_rank: int | None = None
    fts_rank: int | None = None
    rrf_score: float = 0.0


VECTOR_SQL = text(
    """
    SELECT c.id, c.document_id, d.title, c.ord, c.text, c.heading_path,
           1 - (c.embedding <=> CAST(:query_vector AS vector)) AS similarity
    FROM chunks c
    JOIN documents d ON d.id = c.document_id
    WHERE (CAST(:document_ids AS uuid[]) IS NULL
           OR c.document_id = ANY(CAST(:document_ids AS uuid[])))
    ORDER BY c.embedding <=> CAST(:query_vector AS vector)
    LIMIT CAST(:top_k AS integer)
    """
)

FTS_SQL = text(
    """
    WITH q AS (
        SELECT to_tsquery(
            CAST(:lang AS regconfig),
            NULLIF(
                array_to_string(
                    tsvector_to_array(to_tsvector(CAST(:lang AS regconfig), :question)),
                    ' | '
                ),
                ''
            )
        ) AS query
    )
    SELECT c.id, c.document_id, d.title, c.ord, c.text, c.heading_path,
           ts_rank_cd(c.tsv, q.query, 32) AS fts_score
    FROM chunks c
    JOIN documents d ON d.id = c.document_id
    CROSS JOIN q
    WHERE q.query IS NOT NULL
      AND c.tsv @@ q.query
      AND (CAST(:document_ids AS uuid[]) IS NULL
           OR c.document_id = ANY(CAST(:document_ids AS uuid[])))
    ORDER BY fts_score DESC
    LIMIT CAST(:top_k AS integer)
    """
)


class ChunkRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def bulk_insert(self, chunks: list[Chunk]) -> None:
        self.session.add_all(chunks)
        await self.session.flush()

    async def delete_for_document(self, document_id: uuid.UUID) -> None:
        await self.session.execute(delete(Chunk).where(Chunk.document_id == document_id))
        await self.session.flush()

    async def get_many(self, chunk_ids: list[uuid.UUID]) -> list[Chunk]:
        if not chunk_ids:
            return []
        statement = select(Chunk).where(Chunk.id.in_(chunk_ids))
        return list((await self.session.execute(statement)).scalars().all())

    async def list_for_document(self, document_id: uuid.UUID) -> list[Chunk]:
        statement = select(Chunk).where(Chunk.document_id == document_id).order_by(Chunk.ord)
        return list((await self.session.execute(statement)).scalars().all())

    async def search_vector(
        self, query_vector: list[float], top_k: int, document_ids: list[uuid.UUID] | None
    ) -> list[RetrievedChunk]:
        rows = await self.session.execute(
            VECTOR_SQL,
            {
                "query_vector": "[" + ",".join(f"{value:.8f}" for value in query_vector) + "]",
                "top_k": top_k,
                "document_ids": [str(value) for value in document_ids] if document_ids else None,
            },
        )
        return [
            RetrievedChunk(
                chunk_id=row[0],
                document_id=row[1],
                document_title=row[2],
                ord=row[3],
                text=row[4],
                heading_path=row[5],
                similarity=float(row[6]),
                vector_rank=index + 1,
            )
            for index, row in enumerate(rows.all())
        ]

    async def search_fts(
        self, question: str, top_k: int, language: str, document_ids: list[uuid.UUID] | None
    ) -> list[RetrievedChunk]:
        rows = await self.session.execute(
            FTS_SQL,
            {
                "question": question,
                "top_k": top_k,
                "lang": language,
                "document_ids": [str(value) for value in document_ids] if document_ids else None,
            },
        )
        return [
            RetrievedChunk(
                chunk_id=row[0],
                document_id=row[1],
                document_title=row[2],
                ord=row[3],
                text=row[4],
                heading_path=row[5],
                fts_score=float(row[6]),
                fts_rank=index + 1,
            )
            for index, row in enumerate(rows.all())
        ]
