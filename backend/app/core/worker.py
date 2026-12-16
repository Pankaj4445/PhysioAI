from arq import cron
from arq.connections import RedisSettings

from app.core.config import settings
from app.services.notifications import deliver_notices
from app.services.reminders import schedule_exercise_reminders


class WorkerSettings:
    redis_settings = RedisSettings.from_dsn(settings().redis_url)
    functions: list = []
    cron_jobs = [
        cron(deliver_notices, second=30),
        cron(schedule_exercise_reminders, minute=15, second=0),
    ]
    max_jobs = 4
    job_timeout = 90
    keep_result = 0
