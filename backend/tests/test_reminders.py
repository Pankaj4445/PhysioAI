from datetime import UTC, date, datetime, timedelta
from os import getenv
from uuid import uuid4

import pytest
from sqlalchemy import select

from app.db.session import sessions
from app.models import AppointmentNotice, Exercise, ExerciseReminder, Progress, Treatment, User
from app.services.reminders import queue_missed_exercises, scheduled_today

MONDAY = date(2030, 1, 7)


def test_weekly_exercises_end_after_the_plan_duration():
    exercise_id = uuid4()
    plan = Treatment(
        created_at=datetime(2030, 1, 6, tzinfo=UTC),
        content={
            "weeks": 1,
            "exercises": [{"exercise_id": str(exercise_id), "sessions_per_week": 3}],
        },
    )
    assert [
        MONDAY + timedelta(days=offset)
        for offset in range(8)
        if scheduled_today(plan, MONDAY + timedelta(days=offset))
    ] == [MONDAY, MONDAY + timedelta(days=2), MONDAY + timedelta(days=4)]


@pytest.mark.asyncio
@pytest.mark.skipif(not getenv("PHYSIO_TEST_URL"), reason="Requires the integration database")
async def test_reminder_queues_only_unlogged_scheduled_exercise_once():
    async with sessions() as db:
        doctor, patient = [
            User(email=f"{uuid4()}@example.com", role=role, name=role, password_hash="unused")
            for role in ("DOCTOR", "PATIENT")
        ]
        completed, missed = [
            Exercise(name=name, instructions="Test") for name in ("Completed", "Missed")
        ]
        db.add_all([doctor, patient, completed, missed])
        await db.flush()
        db.add_all(
            [
                ExerciseReminder(
                    patient_id=patient.id,
                    email="relative@example.com",
                    enabled_at=datetime(2030, 1, 6, tzinfo=UTC),
                ),
                Progress(
                    patient_id=patient.id,
                    day=MONDAY,
                    content={"completed_exercises": [str(completed.id)]},
                ),
                Treatment(
                    patient_id=patient.id,
                    doctor_id=doctor.id,
                    active=True,
                    created_at=datetime(2030, 1, 6, tzinfo=UTC),
                    content={
                        "weeks": 2,
                        "exercises": [
                            {"exercise_id": str(exercise.id), "sessions_per_week": 3}
                            for exercise in (completed, missed)
                        ],
                    },
                ),
            ]
        )
        await db.flush()
        await queue_missed_exercises(db, MONDAY)
        await queue_missed_exercises(db, MONDAY)
        await queue_missed_exercises(db, MONDAY + timedelta(days=1))
        notices = list(
            await db.scalars(
                select(AppointmentNotice).where(AppointmentNotice.reminder_patient_id == patient.id)
            )
        )
        assert len(notices) == 1
        assert notices[0].recipient == "relative@example.com"
        assert notices[0].missed_exercises == {str(missed.id): "Missed"}
        await db.rollback()
