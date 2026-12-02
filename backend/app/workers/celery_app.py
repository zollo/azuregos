"""Celery application + beat schedule for the offline-cache retry loop."""
from __future__ import annotations

import logging

from celery import Celery
from celery.signals import setup_logging
from zollo_platform.observability import configure_logging

from app.config import settings

celery_app = Celery(
    "azuregos",
    broker=settings.redis_url,
    backend=settings.redis_url,
)

celery_app.conf.update(
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    timezone="UTC",
    enable_utc=True,
    task_track_started=True,
    # Periodically drain the cache of tickets that failed to reach ADO.
    beat_schedule={
        "retry-pending-tickets": {
            "task": "app.workers.tasks.retry_pending_tickets",
            "schedule": float(settings.ado_retry_interval_seconds),
        }
    },
)


@setup_logging.connect
def _json_logs(loglevel: int | str | None = None, **_: object) -> None:
    """Worker and beat log JSON lines to stdout like the API, instead of Celery's format
    (still at the --loglevel they were started with)."""
    if isinstance(loglevel, int):
        loglevel = logging.getLevelName(loglevel)
    configure_logging("azuregos-worker", level=loglevel or "INFO")


# Ensure tasks are registered when the worker imports the app.
celery_app.autodiscover_tasks(["app.workers"])

from app.workers import tasks  # noqa: E402,F401  (register tasks)
