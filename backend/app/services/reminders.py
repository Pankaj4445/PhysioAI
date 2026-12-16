from datetime import UTC, date, datetime, time, timedelta
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.db.session import sessions
from app.models import AppointmentNotice, Exercise, ExerciseReminder, Progress, Treatment


def scheduled_today(plan: Treatment, day: date) -> set[UUID]:
    first_day = plan.created_at.astimezone(UTC).date() + timedelta(days=1)
    if not first_day <= day < first_day + timedelta(weeks=plan.content["weeks"]):
        return set()
    return {
        UUID(item["exercise_id"])
        for item in plan.content["exercises"]
        if day.weekday()
        in {
            index * 7 // item.get("sessions_per_week", 3)
            for index in range(item.get("sessions_per_week", 3))
        }
    }


async def queue_missed_exercises(db: AsyncSession, day: date):
    deadline = datetime.combine(day + timedelta(days=1), time.min, UTC)
    rows = await db.execute(
        select(ExerciseReminder, Treatment, Progress)
        .join(Treatment, Treatment.patient_id == ExerciseReminder.patient_id)
        .outerjoin(Progress, (Progress.patient_id == Treatment.patient_id) & (Progress.day == day))
        .where(Treatment.active, ExerciseReminder.enabled_at < deadline)
    )
    pending: dict[UUID, tuple[str, set[UUID]]] = {}
    for preference, plan, log in rows:
        completed = {UUID(key) for key in log.content["completed_exercises"]} if log else set()
        missed = scheduled_today(plan, day) - completed
        if missed:
            pending.setdefault(preference.patient_id, (preference.email, set()))[1].update(missed)
    all_ids = {exercise_id for _, exercise_ids in pending.values() for exercise_id in exercise_ids}
    if not all_ids:
        return
    names = dict(
        (await db.execute(select(Exercise.id, Exercise.name).where(Exercise.id.in_(all_ids))))
        .tuples()
        .all()
    )
    for patient_id, (email, exercise_ids) in pending.items():
        missed_exercises = {str(key): names[key] for key in sorted(exercise_ids) if key in names}
        if missed_exercises:
            await db.execute(
                insert(AppointmentNotice)
                .values(
                    recipient=email,
                    reminder_patient_id=patient_id,
                    reminder_day=day,
                    missed_exercises=missed_exercises,
                )
                .on_conflict_do_nothing(index_elements=["reminder_patient_id", "reminder_day"])
            )


async def schedule_exercise_reminders(ctx):
    if settings().smtp_host:
        async with sessions.begin() as db:
            await queue_missed_exercises(db, datetime.now(UTC).date() - timedelta(days=1))
