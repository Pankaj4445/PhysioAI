"""Create the initial schema with PostgreSQL search and booking constraints."""

from alembic import op

revision = "0001"
down_revision = None


DDL = (
    """
    CREATE TABLE users (
        email VARCHAR(254) NOT NULL,
        name VARCHAR(120) NOT NULL,
        role VARCHAR(12) NOT NULL,
        password_hash VARCHAR(512) NOT NULL,
        profile JSONB NOT NULL,
        id UUID NOT NULL,
        created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
        PRIMARY KEY (id),
        CHECK (role in ('DOCTOR', 'PATIENT', 'ADMIN')),
        UNIQUE (email)
    )
    """,
    """
    CREATE TABLE assignments (
        doctor_id UUID NOT NULL,
        patient_id UUID NOT NULL,
        PRIMARY KEY (doctor_id, patient_id),
        FOREIGN KEY(doctor_id) REFERENCES users (id),
        FOREIGN KEY(patient_id) REFERENCES users (id)
    )
    """,
    """
    CREATE INDEX ix_assignments_patient_id ON assignments (patient_id)
    """,
    """
    CREATE TABLE refresh_sessions (
        user_id UUID NOT NULL,
        digest VARCHAR(64) NOT NULL,
        expires_at TIMESTAMP WITH TIME ZONE NOT NULL,
        access_id UUID NOT NULL,
        id UUID NOT NULL,
        created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
        PRIMARY KEY (id),
        FOREIGN KEY(user_id) REFERENCES users (id),
        UNIQUE (digest)
    )
    """,
    """
    CREATE INDEX ix_refresh_sessions_user_id ON refresh_sessions (user_id)
    """,
    """
    CREATE TABLE appointments (
        doctor_id UUID NOT NULL,
        patient_id UUID NOT NULL,
        starts_at TIMESTAMP WITH TIME ZONE NOT NULL,
        ends_at TIMESTAMP WITH TIME ZONE NOT NULL,
        status VARCHAR(14) NOT NULL,
        mode VARCHAR(12) NOT NULL,
        id UUID NOT NULL,
        created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
        PRIMARY KEY (id),
        CHECK (starts_at < ends_at),
        CHECK (status in ('PENDING','CONFIRMED','COMPLETED','CANCELLED','RESCHEDULED')),
        CONSTRAINT doctor_no_overlap EXCLUDE USING gist (doctor_id WITH =, tstzrange(starts_at, ends_at, '[)') WITH &&) WHERE (status in ('PENDING','CONFIRMED')),
        CONSTRAINT patient_no_overlap EXCLUDE USING gist (patient_id WITH =, tstzrange(starts_at, ends_at, '[)') WITH &&) WHERE (status in ('PENDING','CONFIRMED')),
        FOREIGN KEY(doctor_id) REFERENCES users (id),
        FOREIGN KEY(patient_id) REFERENCES users (id)
    )
    """,
    """
    CREATE INDEX ix_appointments_patient_id ON appointments (patient_id)
    """,
    """
    CREATE INDEX ix_appointments_doctor_id ON appointments (doctor_id)
    """,
    """
    CREATE TABLE exercises (
        doctor_id UUID,
        name VARCHAR(120) NOT NULL,
        instructions VARCHAR NOT NULL,
        id UUID NOT NULL,
        created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
        PRIMARY KEY (id),
        FOREIGN KEY(doctor_id) REFERENCES users (id)
    )
    """,
    """
    CREATE INDEX ix_exercises_doctor_id ON exercises (doctor_id)
    """,
    """
    CREATE TABLE treatments (
        doctor_id UUID NOT NULL,
        patient_id UUID NOT NULL,
        content JSONB NOT NULL,
        active BOOLEAN NOT NULL,
        id UUID NOT NULL,
        created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
        PRIMARY KEY (id),
        FOREIGN KEY(doctor_id) REFERENCES users (id),
        FOREIGN KEY(patient_id) REFERENCES users (id)
    )
    """,
    """
    CREATE INDEX ix_treatments_doctor_id ON treatments (doctor_id)
    """,
    """
    CREATE INDEX ix_treatments_patient_id ON treatments (patient_id)
    """,
    """
    CREATE TABLE progress (
        patient_id UUID NOT NULL,
        day DATE NOT NULL,
        content JSONB NOT NULL,
        id UUID NOT NULL,
        created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
        PRIMARY KEY (id),
        UNIQUE (patient_id, day),
        FOREIGN KEY(patient_id) REFERENCES users (id)
    )
    """,
    """
    CREATE TABLE clinical_knowledge_entries (
        doctor_id UUID NOT NULL,
        content JSONB NOT NULL,
        version INTEGER NOT NULL,
        status VARCHAR(12) NOT NULL,
        archived BOOLEAN NOT NULL,
        id UUID NOT NULL,
        created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
        PRIMARY KEY (id),
        FOREIGN KEY(doctor_id) REFERENCES users (id)
    )
    """,
    """
    CREATE INDEX ix_clinical_knowledge_entries_doctor_id ON clinical_knowledge_entries (doctor_id)
    """,
    """
    CREATE TABLE conversations (
        owner_id UUID NOT NULL,
        patient_id UUID NOT NULL,
        id UUID NOT NULL,
        created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
        PRIMARY KEY (id),
        FOREIGN KEY(owner_id) REFERENCES users (id),
        FOREIGN KEY(patient_id) REFERENCES users (id)
    )
    """,
    """
    CREATE INDEX ix_conversations_owner_id ON conversations (owner_id)
    """,
    """
    CREATE TABLE video_jobs (
        doctor_id UUID NOT NULL,
        treatment_id UUID NOT NULL,
        exercise_id UUID NOT NULL,
        prompt VARCHAR NOT NULL,
        status VARCHAR(12) NOT NULL,
        metadata_json JSONB,
        processing_since TIMESTAMP WITH TIME ZONE,
        id UUID NOT NULL,
        created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
        PRIMARY KEY (id),
        FOREIGN KEY(doctor_id) REFERENCES users (id),
        FOREIGN KEY(treatment_id) REFERENCES treatments (id),
        FOREIGN KEY(exercise_id) REFERENCES exercises (id)
    )
    """,
    """
    CREATE INDEX ix_video_jobs_treatment_id ON video_jobs (treatment_id)
    """,
    """
    CREATE INDEX ix_video_jobs_doctor_id ON video_jobs (doctor_id)
    """,
    """
    CREATE TABLE knowledge_chunks (
        entry_id UUID,
        doctor_id UUID,
        digest VARCHAR(64) NOT NULL,
        title VARCHAR NOT NULL,
        body VARCHAR NOT NULL,
        source VARCHAR,
        category VARCHAR(32) NOT NULL,
        region VARCHAR,
        severity VARCHAR,
        embedding vector(384) NOT NULL,
        embedding_provider VARCHAR(16) NOT NULL,
        search_vector TSVECTOR GENERATED ALWAYS AS (to_tsvector('english', body)) STORED NOT NULL,
        id UUID NOT NULL,
        created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
        PRIMARY KEY (id),
        FOREIGN KEY(entry_id) REFERENCES clinical_knowledge_entries (id) ON DELETE CASCADE,
        FOREIGN KEY(doctor_id) REFERENCES users (id),
        UNIQUE (digest)
    )
    """,
    """
    CREATE INDEX ix_knowledge_chunks_doctor_id ON knowledge_chunks (doctor_id)
    """,
    """
    CREATE INDEX chunks_fts ON knowledge_chunks USING gin (search_vector)
    """,
    """
    CREATE INDEX chunks_trigram ON knowledge_chunks USING gin (body gin_trgm_ops)
    """,
    """
    CREATE INDEX chunks_embedding ON knowledge_chunks USING hnsw (embedding vector_cosine_ops)
    """,
    """
    CREATE INDEX ix_knowledge_chunks_entry_id ON knowledge_chunks (entry_id)
    """,
    """
    CREATE TABLE messages (
        conversation_id UUID NOT NULL,
        role VARCHAR(12) NOT NULL,
        body VARCHAR NOT NULL,
        citations JSONB NOT NULL,
        id UUID NOT NULL,
        created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
        PRIMARY KEY (id),
        FOREIGN KEY(conversation_id) REFERENCES conversations (id) ON DELETE CASCADE
    )
    """,
    """
    CREATE INDEX ix_messages_conversation_id ON messages (conversation_id)
    """,
)


def upgrade():
    for extension in ("vector", "pg_trgm", "btree_gist"):
        op.execute(f"CREATE EXTENSION IF NOT EXISTS {extension}")
    for statement in DDL:
        op.execute(statement)


def downgrade():
    op.drop_table("video_jobs")
    op.drop_table("messages")
    op.drop_table("knowledge_chunks")
    op.drop_table("treatments")
    op.drop_table("refresh_sessions")
    op.drop_table("progress")
    op.drop_table("exercises")
    op.drop_table("conversations")
    op.drop_table("clinical_knowledge_entries")
    op.drop_table("assignments")
    op.drop_table("appointments")
    op.drop_table("users")
