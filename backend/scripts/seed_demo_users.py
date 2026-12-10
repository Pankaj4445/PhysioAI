import argparse
import asyncio
from secrets import token_urlsafe

from anyio import to_thread
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert

from app.core.config import settings
from app.core.security import hasher
from app.db.session import engine, sessions
from app.models import Assignment, Exercise, User

DOCTOR = "doctor@physioai-example.com"
PATIENT = "patient@physioai-example.com"
EXERCISES = {
    "Seated knee extension": "Sit with both feet supported. Slowly straighten the prescribed knee, pause as directed, then lower with control.",
    "Shoulder pendulum": "Support yourself with your other arm. Let the prescribed arm relax and use a small body shift to guide gentle motion.",
    "Supported heel raise": "Hold stable support. Rise onto your toes, pause, and lower both heels at the pace your physiotherapist prescribed.",
}


async def seed(password: str):
    if settings().environment != "development":
        raise SystemExit("Demo seeding requires ENVIRONMENT=development")
    if not 12 <= len(password) <= 128:
        raise SystemExit("Demo password must contain 12–128 characters")
    async with sessions.begin() as db:
        users = []
        for email, name, role, profile in [
            (
                DOCTOR,
                "Maya Shah",
                "DOCTOR",
                {
                    "specialization": "Musculoskeletal rehabilitation",
                    "license_number": "DEMO-ONLY",
                    "clinic": "PhysioAI Demo Clinic",
                    "bio": "Synthetic practice profile.",
                    "duration": 30,
                    "availability": [
                        {"weekday": day, "start_minute": 540, "end_minute": 1020}
                        for day in range(7)
                    ],
                    "blocked_dates": [],
                },
            ),
            (
                PATIENT,
                "Jordan Lee",
                "PATIENT",
                {"primary_complaint": "Synthetic knee rehabilitation follow-up"},
            ),
        ]:
            row = await db.scalar(select(User).where(User.email == email))
            if row is None:
                row = User(
                    email=email,
                    name=name,
                    role=role,
                    profile=profile,
                    password_hash=await to_thread.run_sync(hasher.hash, password),
                )
                db.add(row)
                await db.flush()
            users.append(row)
        await db.execute(
            insert(Assignment)
            .values(doctor_id=users[0].id, patient_id=users[1].id)
            .on_conflict_do_nothing()
        )
        for name, instructions in EXERCISES.items():
            if (
                await db.scalar(
                    select(Exercise.id).where(Exercise.name == name, Exercise.doctor_id.is_(None))
                )
                is None
            ):
                db.add(Exercise(name=name, instructions=instructions))
    await engine.dispose()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Create synthetic doctor and patient accounts for development"
    )
    parser.add_argument("--password", default=None)
    args = parser.parse_args()
    password = args.password or token_urlsafe(21)
    asyncio.run(seed(password))
    print(f"Demo accounts: {DOCTOR}, {PATIENT}. Newly created accounts use password: {password}")
