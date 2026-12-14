import logging

from celery import shared_task
from django.conf import settings

from . import cache, services
from .schedule import is_archive_time, is_sync_window

logger = logging.getLogger(__name__)


def _should_run() -> bool:
    if not settings.MARKET_SYNC_ENFORCE_WINDOW or is_sync_window():
        return True
    try:
        return cache.snapshot_size() == 0
    except Exception:
        logger.exception("Could not check the snapshot size; skipping sync")
        return False


def _ensure_static_data() -> None:
    """Schedule a static data sync if none is stored yet (at most once per 10 minutes)."""
    try:
        if cache.get_static_version() is not None:
            return
        if cache.claim_static_retry(600):
            sync_static_data.delay()
    except Exception:
        logger.exception("Could not check static data; skipping")


@shared_task(
    name="market_data.sync_snapshot",
    ignore_result=True,
    soft_time_limit=35,
    time_limit=40,
)
def sync_snapshot(force: bool = False) -> None:
    _ensure_static_data()
    if not force and not _should_run():
        return

    try:
        summary = services.sync_full_snapshot()
    except Exception:
        logger.exception("Market snapshot sync failed")
        return

    if summary.get("status") == "ok":
        logger.info(
            "Market snapshot synced: stored=%s duration_ms=%s",
            summary["stored"],
            summary["duration_ms"],
        )
    else:
        logger.info("Market snapshot sync skipped: %s", summary.get("reason"))


@shared_task(
    name="market_data.sync_static_data",
    ignore_result=True,
    soft_time_limit=50,
    time_limit=55,
)
def sync_static_data() -> None:
    try:
        summary = services.sync_static_data()
    except Exception:
        logger.exception("Market static data sync failed")
        return
    logger.info("Market static data sync finished: %s", summary)


@shared_task(
    name="market_data.archive_end_of_day",
    ignore_result=True,
    soft_time_limit=100,
    time_limit=120,
)
def archive_end_of_day(force: bool = False) -> None:
    if not force and not is_archive_time():
        return

    try:
        summary = services.archive_end_of_day(force=force)
    except Exception:
        logger.exception("End-of-day archive failed")
        return

    if summary.get("status") == "ok":
        logger.info(
            "End-of-day archive stored: date=%s stored=%s",
            summary["trade_date"],
            summary["stored"],
        )
    else:
        logger.debug("End-of-day archive skipped: %s", summary.get("reason"))