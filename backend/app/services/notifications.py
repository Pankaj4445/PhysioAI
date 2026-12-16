import logging
import smtplib
import ssl
from datetime import UTC, datetime, timedelta
from email.message import EmailMessage
from uuid import UUID

from anyio import to_thread
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.db.session import sessions
from app.models import AppointmentNotice, ExerciseReminder, Invoice, Notification, Progress

logger = logging.getLogger(__name__)


def send_email(notice: AppointmentNotice, invoice: Invoice | None, missed: list[str] | None = None):
    config = settings()
    email = EmailMessage()
    email["From"] = config.smtp_from
    email["To"] = notice.recipient
    email["Message-ID"] = f"<{notice.id}@{config.smtp_from.rsplit('@', 1)[-1]}>"
    if missed:
        email["Subject"] = "PhysioAI exercise reminder"
        exercise_list = "\n".join(f"- {name}" for name in missed)
        email.set_content(
            f"These scheduled exercises were not logged as completed for {notice.reminder_day} (UTC):\n"
            f"{exercise_list}\n\nPlease check in about their exercise routine."
        )
    elif invoice is None:
        email["Subject"] = "PhysioAI appointment activity"
        email.set_content(
            "An appointment has been updated. Sign in to PhysioAI to review your schedule."
        )
    else:
        major, minor = divmod(invoice.amount_minor, 100)
        email["Subject"] = "New PhysioAI invoice"
        email.set_content(
            f"Invoice {invoice.id}\nAmount due: {invoice.currency} {major}.{minor:02d}\n"
            "Sign in to PhysioAI and open Invoices for the full details."
        )
    with smtplib.SMTP_SSL(
        config.smtp_host, config.smtp_port, timeout=8, context=ssl.create_default_context()
    ) as smtp:
        if config.smtp_username:
            smtp.login(config.smtp_username, config.smtp_password)
        smtp.send_message(email)


async def deliver_notices(ctx):
    if not settings().smtp_host:
        return
    for _ in range(5):
        async with sessions.begin() as db:
            notice = await db.scalar(
                select(AppointmentNotice)
                .where(
                    ~AppointmentNotice.finished, AppointmentNotice.next_attempt <= datetime.now(UTC)
                )
                .order_by(AppointmentNotice.next_attempt)
                .limit(1)
                .with_for_update(skip_locked=True)
            )
            if notice is None:
                return
            try:
                invoice = await db.get(Invoice, notice.invoice_id) if notice.invoice_id else None
                missed = None
                if notice.reminder_patient_id and notice.reminder_day:
                    preference = await db.scalar(
                        select(ExerciseReminder).where(
                            ExerciseReminder.patient_id == notice.reminder_patient_id,
                            ExerciseReminder.email == notice.recipient,
                        )
                    )
                    log = await db.scalar(
                        select(Progress).where(
                            Progress.patient_id == notice.reminder_patient_id,
                            Progress.day == notice.reminder_day,
                        )
                    )
                    completed = set(log.content["completed_exercises"]) if log else set()
                    missed = sorted(
                        {
                            name
                            for key, name in (notice.missed_exercises or {}).items()
                            if key not in completed
                        }
                    )
                    if (
                        preference is None
                        or preference.enabled_at.date() > notice.reminder_day
                        or not missed
                    ):
                        notice.finished = True
                        continue
                await to_thread.run_sync(send_email, notice, invoice, missed)
            except (OSError, smtplib.SMTPException):
                notice.attempts += 1
                notice.finished = notice.attempts >= 5
                notice.next_attempt = datetime.now(UTC) + timedelta(minutes=2**notice.attempts)
                logger.warning("Email notification delivery failed for notice %s", notice.id)
            else:
                notice.finished = True


def notify(db: AsyncSession, recipient_id: UUID, title: str, destination: str):
    db.add(Notification(recipient_id=recipient_id, title=title, destination=destination))
