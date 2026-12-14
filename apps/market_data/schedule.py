from datetime import datetime, time
from typing import Optional
from zoneinfo import ZoneInfo

from django.conf import settings


def _parse_hhmm(value: str) -> time:
    hours, minutes = value.split(":")
    return time(int(hours), int(minutes))


def _local_now(now: Optional[datetime] = None) -> datetime:
    zone = ZoneInfo(settings.MARKET_TIMEZONE)
    return (now or datetime.now(zone)).astimezone(zone)


def is_sync_window(now: Optional[datetime] = None) -> bool:
    """True when the market is open for syncing (trading weekday and inside the time window)."""
    local = _local_now(now)

    if local.weekday() not in settings.MARKET_TRADING_WEEKDAYS:
        return False

    start = _parse_hhmm(settings.MARKET_SYNC_START)
    end = _parse_hhmm(settings.MARKET_SYNC_END)
    return start <= local.time().replace(second=0, microsecond=0) <= end


def is_archive_time(now: Optional[datetime] = None) -> bool:
    """True on a trading weekday once the local time has reached the archive time."""
    local = _local_now(now)

    if local.weekday() not in settings.MARKET_TRADING_WEEKDAYS:
        return False

    archive_at = _parse_hhmm(settings.MARKET_ARCHIVE_TIME)
    return local.time().replace(second=0, microsecond=0) >= archive_at