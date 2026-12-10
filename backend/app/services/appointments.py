from datetime import UTC, date, datetime, time, timedelta
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.dependencies import scoped_patient
from app.core.config import settings
from app.models import Appointment, AppointmentNotice, Assignment, User
from app.repositories.base import AppointmentRepository
from app.schemas import AppointmentChange, Booking

ACTIVE = ("PENDING", "CONFIRMED")
TRANSITIONS = {
    "PENDING": {"CONFIRMED", "CANCELLED", "RESCHEDULED"},
    "CONFIRMED": {"COMPLETED", "CANCELLED", "RESCHEDULED"},
}


def scheduled_slots(profile: dict, day: date) -> list[tuple[datetime, datetime]]:
    if day.isoformat() in profile.get("blocked_dates", []):
        return []
    opening = datetime.combine(day, time.min, UTC)
    duration = profile.get("duration", 30)
    starts = {
        minute
        for window in profile.get("availability", [])
        if window["weekday"] == day.weekday()
        for minute in range(window["start_minute"], window["end_minute"] - duration + 1, duration)
    }
    return [
        (opening + timedelta(minutes=minute), opening + timedelta(minutes=minute + duration))
        for minute in sorted(starts)
    ]


class AppointmentService:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def doctor(self, doctor_id: UUID, lock: bool = False) -> User:
        query = select(User).where(User.id == doctor_id, User.role == "DOCTOR")
        if lock:
            query = query.with_for_update().execution_options(populate_existing=True)
        doctor = await self.db.scalar(query)
        if doctor is None:
            raise HTTPException(404, "Doctor not found")
        return doctor

    async def slots(self, doctor_id: UUID, day: date):
        doctor = await self.doctor(doctor_id)
        slots = scheduled_slots(doctor.profile, day)
        if not slots:
            return []
        busy = (
            await self.db.scalars(
                select(Appointment).where(
                    Appointment.doctor_id == doctor_id,
                    Appointment.status.in_(ACTIVE),
                    Appointment.ends_at > slots[0][0],
                    Appointment.starts_at < slots[-1][1],
                )
            )
        ).all()
        now = datetime.now(UTC)
        return [
            start
            for start, end in slots
            if start > now
            and not any(item.starts_at < end and item.ends_at > start for item in busy)
        ]

    @staticmethod
    def end_time(doctor: User, starts_at: datetime) -> datetime:
        starts_at = starts_at.astimezone(UTC)
        now = datetime.now(UTC)
        if now < starts_at <= now + timedelta(days=90):
            for start, end in scheduled_slots(doctor.profile, starts_at.date()):
                if starts_at == start:
                    return end
        raise HTTPException(422, "Choose a future slot within the next 90 days")

    async def commit(self, recipient_id: UUID):
        if settings().smtp_host:
            with self.db.no_autoflush:
                recipient = await self.db.get(User, recipient_id)
            if recipient is not None:
                self.db.add(AppointmentNotice(recipient=recipient.email))
        try:
            await self.db.commit()
        except IntegrityError as error:
            await self.db.rollback()
            raise HTTPException(409, "This time overlaps an existing appointment") from error

    async def book(self, actor: User, data: Booking):
        if actor.role == "PATIENT" and data.patient_id in (None, actor.id):
            patient = actor
        elif actor.role == "DOCTOR" and actor.id == data.doctor_id and data.patient_id:
            patient = await scoped_patient(self.db, actor, data.patient_id)
        else:
            raise HTTPException(403, "Cannot book for this patient")
        doctor = await self.doctor(data.doctor_id, lock=True)
        appointment = Appointment(
            doctor_id=doctor.id,
            patient_id=patient.id,
            starts_at=data.starts_at,
            ends_at=self.end_time(doctor, data.starts_at),
            mode=data.mode,
        )
        self.db.add(appointment)
        await self.commit(doctor.id if actor.role == "PATIENT" else patient.id)
        return appointment

    async def update(self, actor: User, key: UUID, data: AppointmentChange):
        repository = AppointmentRepository(self.db)
        existing = await repository.get(key)
        if existing is None or actor.id not in (existing.doctor_id, existing.patient_id):
            raise HTTPException(404, "Appointment not found")
        doctor = await self.doctor(existing.doctor_id, lock=True)
        appointment = await repository.for_update(key)
        if appointment is None:
            raise HTTPException(404, "Appointment not found")
        if data.status not in TRANSITIONS.get(appointment.status, set()):
            raise HTTPException(409, "Appointment cannot move to that status")
        if actor.role == "PATIENT" and data.status not in ("CANCELLED", "RESCHEDULED"):
            raise HTTPException(403, "Only the doctor can set that status")
        appointment.status = data.status
        if data.status == "CONFIRMED":
            await self.db.execute(
                insert(Assignment)
                .values(
                    doctor_id=appointment.doctor_id,
                    patient_id=appointment.patient_id,
                )
                .on_conflict_do_nothing()
            )
        if data.status == "RESCHEDULED":
            if data.starts_at is None:
                raise HTTPException(422, "Select a replacement slot")
            await self.db.flush()
            appointment = Appointment(
                doctor_id=doctor.id,
                patient_id=appointment.patient_id,
                starts_at=data.starts_at,
                ends_at=self.end_time(doctor, data.starts_at),
                mode=appointment.mode,
            )
            self.db.add(appointment)
        await self.commit(doctor.id if actor.role == "PATIENT" else appointment.patient_id)
        return appointment
