from arq import cron
from arq.connections import RedisSettings

from app.core.config import settings
from app.services.notifications import deliver_notices


class WorkerSettings:
    redis_settings = RedisSettings.from_dsn(settings().redis_url)
    functions: list = []
    cron_jobs = [cron(deliver_notices, second=30)]
    max_jobs = 4
    job_timeout = 90
    keep_result = 0
