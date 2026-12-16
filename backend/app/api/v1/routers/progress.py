from datetime import UTC, datetime
from uuid import UUID

from fastapi import APIRouter, HTTPException
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert

from app.api.v1.dependencies import DB, Actor, Patient, scoped_patient
from app.models import Progress, Treatment
from app.schemas import ProgressInput
from app.services.progress import analytics, cutoff, view
from app.services.reminders import scheduled_today

router = APIRouter(tags=["Progress"])


@router.get("/patients/{patient_id}/progress")
async def list_progress(patient_id: UUID, actor: Actor, db: DB):
    await scoped_patient(db, actor, patient_id)
    rows = list(
        await db.scalars(
            select(Progress)
            .where(
                Progress.patient_id == patient_id,
                Progress.day >= cutoff(),
            )
            .order_by(Progress.day)
        )
    )
    query = select(Treatment).where(Treatment.patient_id == patient_id, Treatment.active)
    if actor.role == "DOCTOR":
        query = query.where(Treatment.doctor_id == actor.id)
    plans = list(await db.scalars(query))
    prescribed = max(
        (item["sessions_per_week"] for plan in plans for item in plan.content["exercises"]),
        default=0,
    )
    today = datetime.now(UTC).date()
    return {
        "entries": [view(row) for row in rows],
        "scheduled_exercises": sorted(
            {exercise for plan in plans for exercise in scheduled_today(plan, today)}
        ),
        **analytics(rows, prescribed),
    }


@router.put("/progress")
async def log(data: ProgressInput, actor: Patient, db: DB):
    if not cutoff() <= data.day <= datetime.now(UTC).date():
        raise HTTPException(422, "Log a date within the past 90 days")
    plans = await db.scalars(select(Treatment.content).where(Treatment.patient_id == actor.id))
    allowed = {UUID(item["exercise_id"]) for plan in plans for item in plan["exercises"]}
    if not data.completed_exercises <= allowed:
        raise HTTPException(422, "Completed exercises must belong to your treatment plans")
    row = insert(Progress).values(
        patient_id=actor.id, day=data.day, content=data.model_dump(mode="json")
    )
    result = await db.scalar(
        row.on_conflict_do_update(
            index_elements=[Progress.patient_id, Progress.day],
            set_={"content": row.excluded.content},
        ).returning(Progress)
    )
    await db.commit()
    assert result is not None
    return view(result)
