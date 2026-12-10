from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.dependencies import scoped_patient
from app.models import Exercise, Treatment, User, VideoJob
from app.schemas import Plan
from app.services.media import exercise_video
from app.services.notifications import notify


class TreatmentService:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def get(self, actor: User, treatment_id: UUID) -> Treatment:
        key = Treatment.doctor_id if actor.role == "DOCTOR" else Treatment.patient_id
        plan = await self.db.scalar(
            select(Treatment).where(Treatment.id == treatment_id, key == actor.id)
        )
        if plan is None:
            raise HTTPException(404, "Treatment plan not found")
        await scoped_patient(self.db, actor, plan.patient_id)
        return plan

    async def library(self, doctor_id: UUID, ids: set[UUID] | None = None) -> list[Exercise]:
        query = select(Exercise).where(
            or_(Exercise.doctor_id.is_(None), Exercise.doctor_id == doctor_id)
        )
        if ids is not None:
            query = query.where(Exercise.id.in_(ids))
        else:
            query = query.limit(100)
        return list(await self.db.scalars(query.order_by(Exercise.name, Exercise.id)))

    async def assign(self, actor: User, patient_id: UUID, data: Plan) -> Treatment:
        await scoped_patient(self.db, actor, patient_id)
        await self.db.execute(select(User.id).where(User.id == patient_id).with_for_update())
        ids = {exercise.exercise_id for exercise in data.exercises}
        exercises = await self.library(actor.id, ids)
        if len(exercises) != len(ids):
            raise HTTPException(422, "A prescribed exercise is unavailable")
        missing = [
            item.name
            for item in exercises
            if not exercise_video(actor.id, item.id, item.name).is_file()
        ]
        if missing:
            raise HTTPException(
                422, "Upload an exercise video before assigning: " + ", ".join(missing)
            )
        await self.db.execute(
            update(Treatment)
            .where(
                Treatment.patient_id == patient_id,
                Treatment.doctor_id == actor.id,
                Treatment.active,
            )
            .values(active=False)
        )
        plan = Treatment(
            doctor_id=actor.id, patient_id=patient_id, content=data.model_dump(mode="json")
        )
        self.db.add(plan)
        notify(self.db, patient_id, "A treatment plan was assigned", "/patient/treatment")
        await self.db.commit()
        return plan

    async def plans(self, actor: User, patient_id: UUID):
        await scoped_patient(self.db, actor, patient_id)
        query = select(Treatment).where(Treatment.patient_id == patient_id)
        if actor.role == "DOCTOR":
            query = query.where(Treatment.doctor_id == actor.id)
        plans = list(await self.db.scalars(query.order_by(Treatment.created_at.desc()).limit(50)))
        ids = {UUID(item["exercise_id"]) for plan in plans for item in plan.content["exercises"]}
        exercises = {
            str(row.id): row
            for row in await self.db.scalars(select(Exercise).where(Exercise.id.in_(ids)))
        }
        videos: dict[tuple[UUID, UUID], VideoJob] = {}
        for row in await self.db.scalars(
            select(VideoJob)
            .where(
                VideoJob.treatment_id.in_(
                    [plan.id for plan in plans],
                )
            )
            .order_by(VideoJob.created_at.desc())
        ):
            if row.status == "COMPLETED":
                videos.setdefault((row.treatment_id, row.exercise_id), row)
        return [
            {
                "id": plan.id,
                "doctor_id": plan.doctor_id,
                "active": plan.active,
                "created_at": plan.created_at,
                **plan.content,
                "exercises": [
                    {
                        **item,
                        "name": exercises[item["exercise_id"]].name,
                        "instructions": exercises[item["exercise_id"]].instructions,
                        "video": (
                            {
                                "id": item["exercise_id"],
                                "status": "COMPLETED",
                                "metadata": None,
                                "media_path": f"/treatments/{plan.id}/exercises/{item['exercise_id']}/video",
                            }
                            if exercise_video(
                                plan.doctor_id,
                                UUID(item["exercise_id"]),
                                exercises[item["exercise_id"]].name,
                            ).is_file()
                            else video_view(videos.get((plan.id, UUID(item["exercise_id"]))))
                        ),
                    }
                    for item in plan.content["exercises"]
                ],
            }
            for plan in plans
        ]


def video_view(job: VideoJob | None):
    if job is None:
        return None
    return {"id": job.id, "status": job.status, "metadata": job.metadata_json}
