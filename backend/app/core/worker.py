import logging
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import UUID

from arq import cron
from arq.connections import RedisSettings
from sqlalchemy import select

from app.ai.providers.video import video_provider
from app.core.config import settings
from app.db.session import sessions
from app.models import Exercise, VideoJob
from app.services.notifications import deliver_notices

logger = logging.getLogger(__name__)


async def generate_video(ctx, job_id: str):
    async with sessions() as db:
        job = await db.scalar(select(VideoJob).where(VideoJob.id == UUID(job_id)).with_for_update())
        if job is None or job.status != "QUEUED":
            return
        exercise = await db.get(Exercise, job.exercise_id)
        job.status = "PROCESSING"
        job.processing_since = datetime.now(UTC)
        await db.commit()
    directory = Path(settings().media_dir)
    destination = directory / f"{job_id}.mp4"
    temporary = directory / f"{job_id}.partial"
    try:
        directory.mkdir(parents=True, exist_ok=True)
        assert exercise is not None
        metadata = await video_provider().generate(
            f"Demonstrate {exercise.name}. Instructions: {exercise.instructions}. Visual direction: {job.prompt}",
            temporary,
        )
        temporary.replace(destination)
        status = "COMPLETED"
    except Exception:
        logger.error("Video generation failed for job %s", job_id)
        temporary.unlink(missing_ok=True)
        metadata = None
        status = "FAILED"
    async with sessions() as db:
        current = await db.get(VideoJob, UUID(job_id))
        if current is not None:
            current.status = status
            current.metadata_json = metadata
            current.processing_since = None
            await db.commit()


async def dispatch_video(ctx):
    """Reconcile durable queued jobs when a process stops before enqueueing."""
    async with sessions() as db:
        stalled = await db.scalars(
            select(VideoJob)
            .where(
                VideoJob.status == "PROCESSING",
                VideoJob.processing_since < datetime.now(UTC) - timedelta(minutes=15),
            )
            .limit(100)
            .with_for_update(skip_locked=True)
        )
        for job in stalled:
            job.status = "FAILED"
            job.processing_since = None
        await db.commit()
        ids = await db.scalars(
            select(VideoJob.id)
            .where(VideoJob.status == "QUEUED")
            .order_by(VideoJob.created_at)
            .limit(100)
        )
        for key in ids:
            await ctx["redis"].enqueue_job("generate_video", str(key), _job_id=str(key))


class WorkerSettings:
    redis_settings = RedisSettings.from_dsn(settings().redis_url)
    functions = [generate_video]
    cron_jobs = [
        cron(dispatch_video, second={5, 20, 35, 50}, run_at_startup=True),
        cron(deliver_notices, second=30),
    ]
    max_jobs = 4
    job_timeout = 720
    keep_result = 0
