from celery import Celery

from app.config import get_settings

_s = get_settings()
celery = Celery("chainncheck", broker=_s.redis_url, backend=_s.redis_url)
celery.conf.update(task_acks_late=True, worker_prefetch_multiplier=1, task_track_started=True)


@celery.task(name="ping")
def ping() -> str:
    return "pong"
