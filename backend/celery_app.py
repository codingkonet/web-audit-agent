from celery import Celery
from celery.schedules import crontab
from config import settings

celery_app = Celery(
    "web_audit",
    broker=settings.REDIS_URL,
    backend=settings.REDIS_URL,
    include=["tasks"],
)

celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
    task_track_started=True,
    task_acks_late=True,
    worker_prefetch_multiplier=1,
    result_expires=86400,  # 24h
)

celery_app.conf.beat_schedule = {
    "process-scheduled-scans": {
        "task": "tasks.process_scheduled_scans",
        "schedule": crontab(minute="*/5"),  # every 5 minutes
    },
}
