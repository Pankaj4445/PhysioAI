from uuid import UUID

from fastapi import APIRouter, HTTPException
from sqlalchemy import func, select, update

from app.api.v1.dependencies import DB, Actor, Doctor, scoped_patient
from app.core.config import settings
from app.models import AppointmentNotice, Invoice, Notification, User
from app.schemas import InvoiceCreate
from app.services.notifications import notify

router = APIRouter(tags=["Invoices and notifications"])


def invoice_view(invoice: Invoice, counterpart: str):
    return {
        "id": invoice.id,
        "counterpart": counterpart,
        "description": invoice.description,
        "amount_minor": invoice.amount_minor,
        "currency": invoice.currency,
        "created_at": invoice.created_at,
    }


@router.get("/invoices")
async def invoices(actor: Actor, db: DB, offset: int = 0):
    doctor = actor.role == "DOCTOR"
    owner = Invoice.doctor_id if doctor else Invoice.patient_id
    counterpart = Invoice.patient_id if doctor else Invoice.doctor_id
    rows = await db.execute(
        select(Invoice, User.name)
        .join(User, User.id == counterpart)
        .where(owner == actor.id)
        .order_by(Invoice.created_at.desc(), Invoice.id)
        .offset(max(0, offset))
        .limit(50)
    )
    return [invoice_view(row, name) for row, name in rows]


@router.post("/invoices", status_code=201)
async def issue_invoice(data: InvoiceCreate, actor: Doctor, db: DB):
    patient = await scoped_patient(db, actor, data.patient_id)
    invoice = Invoice(
        doctor_id=actor.id,
        patient_id=patient.id,
        amount_minor=data.amount_minor,
        description=data.description,
        currency=data.currency,
    )
    db.add(invoice)
    await db.flush()
    email_queued = bool(data.email_patient and patient.email and settings().smtp_host)
    if email_queued:
        db.add(AppointmentNotice(recipient=patient.email, invoice_id=invoice.id))
    notify(db, patient.id, "You received an invoice", "/patient/invoices")
    await db.commit()
    return {**invoice_view(invoice, patient.name), "email_queued": email_queued}


@router.get("/notifications")
async def inbox(actor: Actor, db: DB):
    scope = Notification.recipient_id == actor.id
    unread = await db.scalar(
        select(func.count()).select_from(Notification).where(scope, ~Notification.read)
    )
    rows = await db.scalars(
        select(Notification)
        .where(scope)
        .order_by(Notification.read, Notification.created_at.desc())
        .limit(50)
    )
    return {
        "unread": unread,
        "items": [
            {
                "id": row.id,
                "title": row.title,
                "destination": row.destination,
                "read": row.read,
                "created_at": row.created_at,
            }
            for row in rows
        ],
    }


@router.patch("/notifications/read", status_code=204)
async def read_all(actor: Actor, db: DB):
    await db.execute(
        update(Notification)
        .where(Notification.recipient_id == actor.id, ~Notification.read)
        .values(read=True)
    )
    await db.commit()


@router.patch("/notifications/{notification_id}/read", status_code=204)
async def read_item(notification_id: UUID, actor: Actor, db: DB):
    result = await db.scalar(
        update(Notification)
        .where(Notification.id == notification_id, Notification.recipient_id == actor.id)
        .values(read=True)
        .returning(Notification.id)
    )
    if result is None:
        raise HTTPException(404, "Notification not found")
    await db.commit()
