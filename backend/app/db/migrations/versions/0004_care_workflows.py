"""Add reschedule proposals, invoices, and in-app notifications."""

import sqlalchemy as sa
from alembic import op

revision = "0004"
down_revision = "0003"


def upgrade():
    op.execute(
        "UPDATE video_jobs SET status = 'FAILED', processing_since = NULL WHERE status IN ('QUEUED', 'PROCESSING')"
    )
    op.add_column("appointments", sa.Column("proposed_start", sa.DateTime(timezone=True)))
    op.add_column("appointments", sa.Column("proposal_by", sa.Uuid()))
    op.create_foreign_key(
        "appointment_proposer_fk", "appointments", "users", ["proposal_by"], ["id"]
    )
    op.create_table(
        "notifications",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column("recipient_id", sa.Uuid(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("title", sa.String(150), nullable=False),
        sa.Column("destination", sa.String(180), nullable=False),
        sa.Column("read", sa.Boolean(), nullable=False),
    )
    op.create_index("ix_notifications_recipient_id", "notifications", ["recipient_id"])
    op.create_table(
        "invoices",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column("doctor_id", sa.Uuid(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("patient_id", sa.Uuid(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("description", sa.String(500), nullable=False),
        sa.Column("currency", sa.String(3), nullable=False),
        sa.Column("amount_minor", sa.Integer(), nullable=False),
    )
    for field in ("doctor_id", "patient_id"):
        op.create_index(f"ix_invoices_{field}", "invoices", [field])
    op.add_column("appointment_notices", sa.Column("invoice_id", sa.Uuid()))
    op.create_foreign_key(
        "notice_invoice_fk", "appointment_notices", "invoices", ["invoice_id"], ["id"]
    )


def downgrade():
    op.drop_constraint("notice_invoice_fk", "appointment_notices", type_="foreignkey")
    op.drop_column("appointment_notices", "invoice_id")
    op.drop_table("invoices")
    op.drop_table("notifications")
    op.drop_constraint("appointment_proposer_fk", "appointments", type_="foreignkey")
    op.drop_column("appointments", "proposal_by")
    op.drop_column("appointments", "proposed_start")
