from datetime import date
from unittest.mock import MagicMock
from uuid import uuid4

from app.core.config import Settings
from app.models import AppointmentNotice, Invoice
from app.services import notifications


def test_invoice_email_contains_reference_and_exact_amount(monkeypatch):
    config = Settings(smtp_host="smtp.example.com", smtp_from="billing@example.com")
    monkeypatch.setattr(notifications, "settings", lambda: config)
    smtp = MagicMock()
    connection = smtp.return_value.__enter__.return_value
    monkeypatch.setattr(notifications.smtplib, "SMTP_SSL", smtp)
    invoice = Invoice(id=uuid4(), amount_minor=10999, currency="INR", description="Private notes")
    notice = AppointmentNotice(id=uuid4(), recipient="patient@example.com", invoice_id=invoice.id)

    notifications.send_email(notice, invoice)

    message = connection.send_message.call_args.args[0]
    assert message["To"] == "patient@example.com"
    assert str(invoice.id) in message.get_content()
    assert "INR 109.99" in message.get_content()
    assert "Private notes" not in message.get_content()


def test_missed_exercise_email_names_the_unlogged_exercises(monkeypatch):
    config = Settings(smtp_host="smtp.example.com", smtp_from="reminders@example.com")
    monkeypatch.setattr(notifications, "settings", lambda: config)
    smtp = MagicMock()
    connection = smtp.return_value.__enter__.return_value
    monkeypatch.setattr(notifications.smtplib, "SMTP_SSL", smtp)
    notice = AppointmentNotice(
        id=uuid4(), recipient="relative@example.com", reminder_day=date(2030, 1, 7)
    )
    notifications.send_email(notice, None, ["Seated knee extension"])
    message = connection.send_message.call_args.args[0]
    assert message["To"] == "relative@example.com"
    assert message["Subject"] == "PhysioAI exercise reminder"
    assert "2030-01-07" in message.get_content()
    assert "Seated knee extension" in message.get_content()
