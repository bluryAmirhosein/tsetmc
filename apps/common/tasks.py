import time

from celery import shared_task
from django.core.cache import cache

HEARTBEAT_CACHE_KEY = "celery:heartbeat"
HEARTBEAT_TTL_SECONDS = 120


@shared_task(name="common.heartbeat", ignore_result=True)
def heartbeat() -> None:
    cache.set(HEARTBEAT_CACHE_KEY, time.time(), timeout=HEARTBEAT_TTL_SECONDS)