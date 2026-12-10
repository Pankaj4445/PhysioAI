from pathlib import Path
from uuid import UUID

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse
from sqlalchemy import select

from app.api.v1.dependencies import DB, Actor, Doctor
from app.core.config import settings
from app.models import Exercise, VideoJob
from app.models import Treatment as TreatmentRecord
from app.schemas import ExerciseCreate, Plan, VideoRequest
from app.services.treatment import TreatmentService, video_view

router = APIRouter(tags=["Treatment"])


def exercise_view(item: Exercise):
    return {"id": item.id, "name": item.name, "instructions": item.instructions}


@router.get("/exercises")
async def library(actor: Doctor, db: DB):
    return [exercise_view(item) for item in await TreatmentService(db).library(actor.id)]


@router.post("/exercises", status_code=201)
async def add_exercise(data: ExerciseCreate, actor: Doctor, db: DB):
    item = Exercise(doctor_id=actor.id, **data.model_dump())
    db.add(item)
    await db.commit()
    return exercise_view(item)


@router.get("/patients/{patient_id}/treatments")
async def plans(patient_id: UUID, actor: Actor, db: DB):
    return await TreatmentService(db).plans(actor, patient_id)


@router.post("/patients/{patient_id}/treatments", status_code=201)
async def assign(patient_id: UUID, data: Plan, actor: Doctor, db: DB):
    row = await TreatmentService(db).assign(actor, patient_id, data)
    return {"id": row.id, **row.content}


@router.post("/treatments/{plan_id}/videos", status_code=202)
async def enqueue(plan_id: UUID, data: VideoRequest, actor: Doctor, db: DB):
    plan = await TreatmentService(db).get(actor, plan_id)
    if str(data.exercise_id) not in {item["exercise_id"] for item in plan.content["exercises"]}:
        raise HTTPException(422, "Exercise is not prescribed in this plan")
    await db.execute(
        select(TreatmentRecord.id).where(TreatmentRecord.id == plan_id).with_for_update()
    )
    existing = await db.scalar(
        select(VideoJob)
        .where(
            VideoJob.treatment_id == plan_id,
            VideoJob.exercise_id == data.exercise_id,
            VideoJob.status.in_(("QUEUED", "PROCESSING")),
        )
        .limit(1)
    )
    if existing:
        return video_view(existing)
    job = VideoJob(
        treatment_id=plan.id, doctor_id=actor.id, exercise_id=data.exercise_id, prompt=data.prompt
    )
    db.add(job)
    await db.commit()
    return video_view(job)


@router.get("/videos/{video_id}/media")
async def video(video_id: UUID, actor: Actor, db: DB):
    job = await db.get(VideoJob, video_id)
    if job is None or job.status != "COMPLETED":
        raise HTTPException(404, "Video not available")
    await TreatmentService(db).get(actor, job.treatment_id)
    path = Path(settings().media_dir) / f"{video_id}.mp4"
    if not path.is_file():
        raise HTTPException(404, "Video file not available")
    return FileResponse(
        path, media_type="video/mp4", headers={"Cache-Control": "private, no-store"}
    )
