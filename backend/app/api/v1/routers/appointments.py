from datetime import date
from uuid import UUID

from fastapi import APIRouter, Query
from sqlalchemy import select

from app.api.v1.dependencies import DB, Actor
from app.models import Appointment, User
from app.schemas import AppointmentChange, Booking
from app.services.appointments import AppointmentService

router = APIRouter(tags=["Appointments"])


def view(item: Appointment, name: str | None = None):
    return {
        "id": item.id,
        "doctor_id": item.doctor_id,
        "patient_id": item.patient_id,
        "starts_at": item.starts_at,
        "ends_at": item.ends_at,
        "status": item.status,
        "mode": item.mode,
        "participant": name,
    }


@router.get("/doctors/{doctor_id}/slots")
async def slots(doctor_id: UUID, day: date, db: DB):
    return await AppointmentService(db).slots(doctor_id, day)


@router.get("/appointments")
async def appointments(actor: Actor, db: DB, offset: int = Query(default=0, ge=0)):
    doctor = actor.role == "DOCTOR"
    own = Appointment.doctor_id if doctor else Appointment.patient_id
    counterpart = Appointment.patient_id if doctor else Appointment.doctor_id
    rows = await db.execute(
        select(Appointment, User.name)
        .join(User, User.id == counterpart)
        .where(own == actor.id)
        .order_by(Appointment.starts_at.desc(), Appointment.id)
        .offset(offset)
        .limit(100)
    )
    return [view(item, name) for item, name in rows]


@router.post("/appointments", status_code=201)
async def book(data: Booking, actor: Actor, db: DB):
    return view(await AppointmentService(db).book(actor, data))


@router.patch("/appointments/{appointment_id}")
async def update(appointment_id: UUID, data: AppointmentChange, actor: Actor, db: DB):
    return view(await AppointmentService(db).update(actor, appointment_id, data))
