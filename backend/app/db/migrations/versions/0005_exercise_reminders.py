"""Add patient opt-in and deduplicated exercise reminder emails."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0005"
down_revision = "0004"


def upgrade():
    op.create_table(
        "exercise_reminders",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column("patient_id", sa.Uuid(), sa.ForeignKey("users.id"), unique=True, nullable=False),
        sa.Column("email", sa.String(254), nullable=False),
        sa.Column("enabled_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.add_column("appointment_notices", sa.Column("reminder_patient_id", sa.Uuid()))
    op.create_foreign_key(
        "notice_reminder_patient_fk",
        "appointment_notices",
        "users",
        ["reminder_patient_id"],
        ["id"],
    )
    op.add_column("appointment_notices", sa.Column("reminder_day", sa.Date()))
    op.add_column("appointment_notices", sa.Column("missed_exercises", JSONB()))
    op.create_unique_constraint(
        "notice_one_reminder_per_day",
        "appointment_notices",
        ["reminder_patient_id", "reminder_day"],
    )


def downgrade():
    op.execute("DELETE FROM appointment_notices WHERE reminder_patient_id IS NOT NULL")
    op.drop_constraint("notice_one_reminder_per_day", "appointment_notices", type_="unique")
    op.drop_constraint("notice_reminder_patient_fk", "appointment_notices", type_="foreignkey")
    for column in ("missed_exercises", "reminder_day", "reminder_patient_id"):
        op.drop_column("appointment_notices", column)
    op.drop_table("exercise_reminders")
