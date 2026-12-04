"""Celery application configured with Redis broker and result backend."""

from celery import Celery

from app.core.config import get_settings

settings = get_settings()

celery_app = Celery(
    "apexmind",
    broker=settings.celery_broker_url,
    backend=settings.celery_result_backend,
    include=["app.worker.tasks"],
)

celery_app.conf.update(
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    timezone="UTC",
    enable_utc=True,
    task_default_queue=settings.celery_default_queue,
    task_acks_late=True,
    task_reject_on_worker_lost=True,
    task_soft_time_limit=settings.worker_task_soft_time_limit_seconds,
    task_time_limit=settings.worker_task_hard_time_limit_seconds,
    worker_prefetch_multiplier=1,
    broker_connection_retry_on_startup=True,
)
