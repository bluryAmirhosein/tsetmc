import logging
import time
from datetime import date, time as dt_time
from typing import Any, Dict, List, Optional
from zoneinfo import ZoneInfo

from django.conf import settings
from django.db import transaction
from django.utils import timezone
from redis.exceptions import LockError

from . import cache, selectors
from .clients.tsetmc_client import TsetmcClient
from .exceptions import TsetmcParseError
from .ingestion.parsers import parse_market_watch, parse_static_data
from .models import DailyQuote

logger = logging.getLogger(__name__)

ARCHIVE_BATCH_SIZE = 1000
_ARCHIVE_SKIP_FIELDS = {"id", "trade_date", "ins_code", "created_at"}


def sync_full_snapshot(client: Optional[TsetmcClient] = None) -> Dict[str, Any]:
    """
    Fetch a full market snapshot and publish it to the cache.
    Only one sync runs at a time; a concurrent call returns a 'skipped' summary.
    """
    lock = cache.new_sync_lock()
    if not lock.acquire(blocking=False):
        logger.info("Snapshot sync skipped: another sync is still running")
        return {"status": "skipped", "reason": "already_running"}

    started = time.monotonic()
    try:
        payload = (client or TsetmcClient()).fetch_market_watch()
        result = parse_market_watch(payload)
        if not result.quotes:
            raise TsetmcParseError("Snapshot contains no valid instruments")

        fetched_at = timezone.now()
        trade_date = fetched_at.astimezone(ZoneInfo(settings.MARKET_TIMEZONE)).date()
        duration_ms = int((time.monotonic() - started) * 1000)

        stored = cache.replace_snapshot(
            result.quotes,
            {
                "mode": "full",
                "fetched_at": fetched_at.isoformat(),
                "trade_date": trade_date.isoformat(),
                "count": len(result.quotes),
                "skipped": result.skipped,
                "duration_ms": duration_ms,
            },
        )
    except Exception as exc:
        cache.record_error(f"{type(exc).__name__}: {exc}")
        raise
    finally:
        try:
            lock.release()
        except LockError:
            logger.warning("Sync lock expired before it was released")

    return {
        "status": "ok",
        "stored": stored,
        "skipped": result.skipped,
        "trade_date": trade_date.isoformat(),
        "fetched_at": fetched_at.isoformat(),
        "duration_ms": duration_ms,
    }


def sync_static_data(client: Optional[TsetmcClient] = None) -> Dict[str, Any]:
    """Fetch the static data (code -> name per type) and store it in the cache."""
    lock = cache.new_static_lock()
    if not lock.acquire(blocking=False):
        return {"status": "skipped", "reason": "already_running"}

    try:
        payload = (client or TsetmcClient()).fetch_static_data()
        maps = parse_static_data(payload)
        stored = cache.replace_static(
            maps, {"fetched_at": timezone.now().isoformat()}
        )
    finally:
        try:
            lock.release()
        except LockError:
            logger.warning("Static data lock expired before it was released")

    return {"status": "ok", "stored": stored}


def _tehran_today() -> date:
    return timezone.now().astimezone(ZoneInfo(settings.MARKET_TIMEZONE)).date()


def _to_time(value: Optional[str]) -> Optional[dt_time]:
    if not value:
        return None
    try:
        return dt_time.fromisoformat(value)
    except ValueError:
        return None


def _to_row(trade_date: date, quote: dict) -> DailyQuote:
    return DailyQuote(
        trade_date=trade_date,
        ins_code=quote["ins_code"],
        isin=quote.get("isin") or "",
        symbol=quote.get("symbol") or "",
        name=quote.get("name") or "",
        industry_code=quote.get("industry_code") or "",
        industry_name=quote.get("industry_name"),
        security_type_code=quote.get("security_type_code"),
        security_type_name=quote.get("security_type_name"),
        volume=quote.get("volume"),
        value=quote.get("value"),
        trade_count=quote.get("trade_count"),
        first_price=quote.get("first_price"),
        high_price=quote.get("high_price"),
        low_price=quote.get("low_price"),
        last_price=quote.get("last_price"),
        close_price=quote.get("close_price"),
        yesterday_close=quote.get("yesterday_close"),
        last_trade_time=_to_time(quote.get("last_trade_time")),
    )


def archive_end_of_day(
    client: Optional[TsetmcClient] = None, force: bool = False
) -> Dict[str, Any]:
    """
    Fetch one last fresh snapshot (ignoring the sync window) and store it as the
    final data of the trading day. Safe to call repeatedly: a day that is already
    archived is skipped unless force=True, and writes are upserts.
    """
    today = _tehran_today()
    if not force and DailyQuote.objects.filter(trade_date=today).exists():
        return {
            "status": "skipped",
            "reason": "already_archived",
            "trade_date": today.isoformat(),
        }

    sync_summary = sync_full_snapshot(client)
    if sync_summary.get("status") != "ok":
        return {"status": "skipped", "reason": "sync_not_completed"}

    trade_date = date.fromisoformat(sync_summary["trade_date"])
    _, quotes = selectors.get_snapshot()
    rows: List[DailyQuote] = [
        _to_row(trade_date, quote) for quote in selectors.enrich_quotes(quotes)
    ]

    update_fields = [
        field.name
        for field in DailyQuote._meta.concrete_fields
        if field.name not in _ARCHIVE_SKIP_FIELDS
    ]
    with transaction.atomic():
        DailyQuote.objects.bulk_create(
            rows,
            batch_size=ARCHIVE_BATCH_SIZE,
            update_conflicts=True,
            unique_fields=["trade_date", "ins_code"],
            update_fields=update_fields,
        )

    return {
        "status": "ok",
        "trade_date": trade_date.isoformat(),
        "stored": len(rows),
    }