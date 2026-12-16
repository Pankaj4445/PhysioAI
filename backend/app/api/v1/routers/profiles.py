from datetime import UTC, datetime, timedelta
from uuid import UUID

from anyio import open_file
from fastapi import APIRouter, HTTPException, Query, Request, Response
from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert

from app.api.v1.dependencies import DB, Actor, Doctor, Patient, scoped_patient
from app.api.v1.routers.auth import user_view
from app.core.config import settings
from app.models import Assignment, ExerciseReminder, Progress, User
from app.schemas import DoctorProfile, ExerciseReminderPreference, PatientProfile
from app.services.media import photo_type, profile_photo, upload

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


@router.get("/patients/me/care-team")
async def care_team(actor: Patient, db: DB):
    rows = await db.scalars(
        select(User)
        .join(Assignment, Assignment.doctor_id == User.id)
        .where(Assignment.patient_id == actor.id)
        .order_by(User.name)
    )
    return [
        {
            "id": item.id,
            "name": item.name,
            "profile": {
                key: item.profile.get(key)
                for key in ("specialization", "clinic", "phone", "address")
            },
        }
        for item in rows
    ]


@router.put("/profile/photo", status_code=204)
async def put_photo(request: Request, actor: Actor, db: DB):
    await upload(request, profile_photo(actor.id), photo=True)


@router.get("/profiles/{user_id}/photo")
async def get_photo(user_id: UUID, actor: Actor, db: DB):
    if user_id != actor.id:
        if actor.role == "DOCTOR":
            await scoped_patient(db, actor, user_id)
        elif actor.role != "PATIENT" or await db.get(Assignment, (user_id, actor.id)) is None:
            raise HTTPException(404, "Profile photo not found")
    path = profile_photo(user_id)
    try:
        async with await open_file(path, "rb") as file:
            content = await file.read()
            media_type = photo_type(content[:8])
    except FileNotFoundError as error:
        raise HTTPException(404, "Profile photo not found") from error
    if media_type is None:
        raise HTTPException(404, "Profile photo not found")
    return Response(
        content,
        media_type=media_type,
        headers={
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.get("/patients/me/exercise-reminder")
async def exercise_reminder(actor: Patient, db: DB):
    email = await db.scalar(
        select(ExerciseReminder.email).where(ExerciseReminder.patient_id == actor.id)
    )
    return {"email": email, "delivery_available": bool(settings().smtp_host)}


@router.put("/patients/me/exercise-reminder")
async def set_exercise_reminder(data: ExerciseReminderPreference, actor: Patient, db: DB):
    if data.email is None:
        await db.execute(delete(ExerciseReminder).where(ExerciseReminder.patient_id == actor.id))
    else:
        row = insert(ExerciseReminder).values(
            patient_id=actor.id, email=data.email, enabled_at=datetime.now(UTC)
        )
        await db.execute(
            row.on_conflict_do_update(
                index_elements=[ExerciseReminder.patient_id],
                set_={"email": row.excluded.email, "enabled_at": row.excluded.enabled_at},
                where=ExerciseReminder.email != row.excluded.email,
            )
        )
    await db.commit()
    return {"email": data.email, "delivery_available": bool(settings().smtp_host)}
