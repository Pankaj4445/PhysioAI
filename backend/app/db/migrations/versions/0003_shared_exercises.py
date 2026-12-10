"""Populate the shared exercise library for clinician-selected plans."""

import sqlalchemy as sa
from alembic import op

revision = "0003"
down_revision = "0002"

EXERCISES = (
    (
        "Seated knee extension",
        "Sit with your thigh supported. Slowly straighten the prescribed knee through the range set by your clinician, then lower with control.",
    ),
    (
        "Shoulder pendulum",
        "Support yourself with your other arm. Relax the prescribed arm and let a small body shift guide the motion shown by your clinician.",
    ),
    (
        "Supported heel raise",
        "Hold a stable support. Rise onto the balls of your feet, then lower slowly, following your clinician’s instructions on weight bearing.",
    ),
    (
        "Supine heel slide",
        "Lie on your back. Slide your heel toward you to bend the knee, then return it along the surface. Stay within the prescribed range.",
    ),
    (
        "Quadriceps set",
        "Rest the leg on a stable surface. Gently tighten the front thigh muscle without lifting the leg, then relax.",
    ),
    (
        "Seated ankle pump",
        "With the leg supported, move the foot up and down at the ankle within your prescribed range.",
    ),
    (
        "Sit-to-stand",
        "Use a stable chair and the support prescribed by your clinician. Stand with control, then sit back down slowly.",
    ),
    (
        "Supported standing hip abduction",
        "Hold stable support. Move the prescribed leg sideways without leaning your trunk, then return slowly.",
    ),
    (
        "Standing calf stretch",
        "Use a stable surface for support. Place the prescribed leg behind you with the heel down, then shift forward gently as directed.",
    ),
    (
        "Scapular retraction",
        "Sit or stand in the position shown by your clinician. Gently draw your shoulder blades toward each other, then relax.",
    ),
    (
        "Supported shoulder table slide",
        "Sit facing a table and support the prescribed arm on it. Slide the arm forward within the prescribed range, then return.",
    ),
    (
        "Seated thoracic rotation",
        "Sit with both feet supported. Turn your upper trunk gently as demonstrated by your clinician, then return to the starting position.",
    ),
)


def upgrade():
    statement = sa.text("""
        INSERT INTO exercises (id, name, instructions)
        SELECT gen_random_uuid(), CAST(:name AS text), :instructions
        WHERE NOT EXISTS (
            SELECT 1 FROM exercises WHERE doctor_id IS NULL AND lower(name) = lower(CAST(:name AS text))
        )
    """)
    for name, instructions in EXERCISES:
        op.get_bind().execute(statement, {"name": name, "instructions": instructions})


def downgrade():
    # Preserve exercises that may already be referenced by treatment plans.
    pass
