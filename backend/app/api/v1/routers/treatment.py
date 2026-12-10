from pathlib import Path
from uuid import UUID

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse

from app.api.v1.dependencies import DB, Actor, Doctor
from app.core.config import settings
from app.models import Exercise, VideoJob
from app.schemas import ExerciseCreate, Plan
from app.services.media import exercise_video, serve, upload
from app.services.treatment import TreatmentService

router = APIRouter(tags=["Treatment"])


def exercise_view(item: Exercise, actor: Doctor):
    return {
        "id": item.id,
        "name": item.name,
        "instructions": item.instructions,
        "has_video": exercise_video(actor.id, item.id, item.name).is_file(),
    }


@router.get("/exercises")
async def library(actor: Doctor, db: DB):
    return [exercise_view(item, actor) for item in await TreatmentService(db).library(actor.id)]


@router.post("/exercises", status_code=201)
async def add_exercise(data: ExerciseCreate, actor: Doctor, db: DB):
    item = Exercise(doctor_id=actor.id, **data.model_dump())
    db.add(item)
    await db.commit()
    return exercise_view(item, actor)


@router.get("/patients/{patient_id}/treatments")
async def plans(patient_id: UUID, actor: Actor, db: DB):
    return await TreatmentService(db).plans(actor, patient_id)


@router.post("/patients/{patient_id}/treatments", status_code=201)
async def assign(patient_id: UUID, data: Plan, actor: Doctor, db: DB):
    row = await TreatmentService(db).assign(actor, patient_id, data)
    return {"id": row.id, **row.content}


@router.put("/exercises/{exercise_id}/video")
async def upload_video(exercise_id: UUID, request: Request, actor: Doctor, db: DB):
    items = await TreatmentService(db).library(actor.id, {exercise_id})
    if not items:
        raise HTTPException(404, "Exercise not found")
    item = items[0]
    await upload(request, exercise_video(actor.id, item.id, item.name))
    return exercise_view(item, actor)


@router.get("/exercises/{exercise_id}/video")
async def preview_video(exercise_id: UUID, actor: Doctor, db: DB):
    items = await TreatmentService(db).library(actor.id, {exercise_id})
    if not items:
        raise HTTPException(404, "Exercise not found")
    return serve(exercise_video(actor.id, exercise_id, items[0].name), "video/mp4")


@router.get("/treatments/{plan_id}/exercises/{exercise_id}/video")
async def assigned_video(plan_id: UUID, exercise_id: UUID, actor: Actor, db: DB):
    plan = await TreatmentService(db).get(actor, plan_id)
    if str(exercise_id) not in {item["exercise_id"] for item in plan.content["exercises"]}:
        raise HTTPException(404, "Exercise not found")
    item = await db.get(Exercise, exercise_id)
    if item is None:
        raise HTTPException(404, "Exercise not found")
    return serve(exercise_video(plan.doctor_id, exercise_id, item.name), "video/mp4")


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
