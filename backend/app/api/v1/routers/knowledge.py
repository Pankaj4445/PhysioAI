from uuid import UUID

from fastapi import APIRouter, Query
from sqlalchemy import select

from app.api.v1.dependencies import DB, Doctor
from app.models import Knowledge
from app.schemas import KnowledgeInput
from app.services.knowledge import KnowledgeService

router = APIRouter(prefix="/knowledge", tags=["Clinical knowledge"])


def view(entry: Knowledge):
    return {
        "id": entry.id,
        "doctor_id": entry.doctor_id,
        "created_at": entry.created_at,
        "version": entry.version,
        "status": entry.status,
        "archived": entry.archived,
        **entry.content,
    }


@router.get("")
async def entries(
    actor: Doctor,
    db: DB,
    search: str = Query(default="", max_length=120),
    entry_type: str | None = None,
    offset: int = Query(default=0, ge=0),
):
    query = select(Knowledge).where(Knowledge.doctor_id == actor.id)
    if search:
        query = query.where(
            Knowledge.content["title"].as_string().icontains(search, autoescape=True)
        )
    if entry_type:
        query = query.where(Knowledge.content["entry_type"].as_string() == entry_type)
    records = await db.scalars(
        query.order_by(Knowledge.created_at.desc(), Knowledge.id).offset(offset).limit(50)
    )
    return [view(entry) for entry in records]


@router.post("", status_code=201)
async def create(data: KnowledgeInput, actor: Doctor, db: DB):
    return view(await KnowledgeService(db, actor.id).save(data))


@router.put("/{entry_id}")
async def update(entry_id: UUID, data: KnowledgeInput, actor: Doctor, db: DB):
    return view(await KnowledgeService(db, actor.id).save(data, entry_id))


@router.delete("/{entry_id}")
async def archive(entry_id: UUID, actor: Doctor, db: DB):
    return view(await KnowledgeService(db, actor.id).archive(entry_id))
