from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.rag.engine import Document, Ingestor
from app.models import Chunk, Knowledge
from app.schemas import KnowledgeInput


class KnowledgeService:
    def __init__(self, db: AsyncSession, doctor_id: UUID):
        self.db = db
        self.doctor_id = doctor_id

    async def get(self, entry_id: UUID) -> Knowledge:
        entry = await self.db.scalar(
            select(Knowledge)
            .where(
                Knowledge.id == entry_id,
                Knowledge.doctor_id == self.doctor_id,
            )
            .with_for_update()
        )
        if entry is None:
            raise HTTPException(404, "Knowledge entry not found")
        return entry

    async def save(self, data: KnowledgeInput, entry_id: UUID | None = None) -> Knowledge:
        if entry_id is None:
            entry = Knowledge(
                doctor_id=self.doctor_id, content=data.model_dump(mode="json"), status="INDEXING"
            )
            self.db.add(entry)
            await self.db.flush()
        else:
            entry = await self.get(entry_id)
            if entry.archived:
                raise HTTPException(409, "Archived entries cannot be edited")
            entry.version += 1
            entry.status = "INDEXING"
            entry.content = data.model_dump(mode="json")
            await self.db.execute(delete(Chunk).where(Chunk.entry_id == entry.id))
        await Ingestor().index(
            self.db,
            Document(
                title=data.title,
                body="\n\n".join(
                    (
                        data.title,
                        data.region,
                        data.symptoms,
                        data.protocol,
                        data.red_flags,
                        data.notes,
                    )
                ),
                category="doctor_clinical_entry",
                source=str(data.reference) if data.reference else None,
                region=data.region,
                severity=data.severity,
                doctor_id=self.doctor_id,
                entry_id=entry.id,
            ),
        )
        entry.status = "INDEXED"
        await self.db.commit()
        return entry

    async def archive(self, entry_id: UUID):
        entry = await self.get(entry_id)
        entry.archived = True
        entry.status = "ARCHIVED"
        await self.db.execute(delete(Chunk).where(Chunk.entry_id == entry.id))
        await self.db.commit()
        return entry
