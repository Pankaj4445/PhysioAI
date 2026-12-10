from datetime import UTC, datetime, timedelta
from uuid import UUID

from fastapi import APIRouter, Query
from sqlalchemy import select

from app.api.v1.dependencies import DB, Doctor, Patient, scoped_patient
from app.api.v1.routers.auth import user_view
from app.models import Assignment, Progress, User
from app.schemas import DoctorProfile, PatientProfile

router = APIRouter(tags=["Profiles"])


@router.get("/doctors")
async def list_doctors(
    db: DB,
    specialization: str = Query(default="", max_length=120),
    offset: int = Query(default=0, ge=0),
):
    query = select(User).where(User.role == "DOCTOR", User.profile.has_key("specialization"))
    if specialization:
        query = query.where(
            User.profile["specialization"].as_string().icontains(specialization, autoescape=True)
        )
    users = await db.scalars(query.order_by(User.name, User.id).offset(offset).limit(50))
    return [
        {
            "id": user.id,
            "name": user.name,
            "profile": {
                key: user.profile[key] for key in ("specialization", "clinic", "bio", "duration")
            },
        }
        for user in users
    ]


@router.put("/doctors/profile")
async def doctor_profile(data: DoctorProfile, actor: Doctor, db: DB):
    actor.profile = data.model_dump(mode="json")
    await db.commit()
    return user_view(actor)


@router.put("/patients/profile")
async def patient_profile(data: PatientProfile, actor: Patient, db: DB):
    actor.profile = data.model_dump(mode="json")
    await db.commit()
    return user_view(actor)


@router.get("/patients")
async def list_patients(actor: Doctor, db: DB, offset: int = Query(default=0, ge=0)):
    users = await db.scalars(
        select(User)
        .join(Assignment, Assignment.patient_id == User.id)
        .where(Assignment.doctor_id == actor.id)
        .order_by(User.name, User.id)
        .offset(offset)
        .limit(50)
    )
    return [user_view(user) for user in users]


@router.get("/patients/alerts")
async def pain_alerts(actor: Doctor, db: DB):
    rows = await db.execute(
        select(User, Progress)
        .join(Assignment, Assignment.patient_id == User.id)
        .join(Progress, Progress.patient_id == User.id)
        .where(
            Assignment.doctor_id == actor.id,
            Progress.day >= datetime.now(UTC).date() - timedelta(days=6),
            Progress.content["pain"].as_integer() >= 8,
        )
        .distinct(User.id)
        .order_by(User.id, Progress.day.desc())
        .limit(100)
    )
    return [
        {"patient_id": user.id, "name": user.name, "day": log.day, "pain": log.content["pain"]}
        for user, log in rows
    ]


@router.get("/patients/{patient_id}")
async def patient_detail(patient_id: UUID, actor: Doctor, db: DB):
    return user_view(await scoped_patient(db, actor, patient_id))
