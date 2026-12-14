import json
import logging
import threading
from collections import Counter
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

import redis
from django.conf import settings

from . import cache
from .exceptions import MarketDataUnavailable
from .ingestion.parsers import STATIC_INDUSTRY_TYPE, normalize_text
from .schedule import is_sync_window

logger = logging.getLogger(__name__)

STALE_AFTER_SECONDS_DEFAULT = 90

ORDERING_FIELDS = (
    "symbol",
    "volume",
    "value",
    "trade_count",
    "first_price",
    "high_price",
    "low_price",
    "last_price",
    "close_price",
    "yesterday_close",
)
DEFAULT_ORDERING = "-value"

_local_lock = threading.Lock()
_local_version: Optional[str] = None
_local_quotes: List[dict] = []

_labels_version: Optional[str] = None
_industry_names: Dict[str, str] = {}
_security_type_names: Dict[str, str] = {}


def reset_local_cache() -> None:
    global _local_version, _local_quotes
    global _labels_version, _industry_names, _security_type_names
    with _local_lock:
        _local_version = None
        _local_quotes = []
        _labels_version = None
        _industry_names = {}
        _security_type_names = {}


def _unavailable(message: str, exc: Exception) -> MarketDataUnavailable:
    logger.exception(message)
    return MarketDataUnavailable("Market data cache is unavailable.")


def _parse_dt(value: Optional[str]) -> Optional[datetime]:
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed


def _to_int(value: Optional[str]) -> Optional[int]:
    try:
        return int(value) if value not in (None, "") else None
    except ValueError:
        return None


def get_status() -> Dict[str, Any]:
    try:
        meta = cache.get_meta()
    except redis.RedisError as exc:
        raise _unavailable("Redis unavailable while reading market meta", exc) from exc

    fetched_at = _parse_dt(meta.get("fetched_at"))
    age: Optional[float] = None
    if fetched_at is not None:
        age = max((datetime.now(timezone.utc) - fetched_at).total_seconds(), 0.0)

    threshold = getattr(
        settings, "MARKET_STALE_AFTER_SECONDS", STALE_AFTER_SECONDS_DEFAULT
    )
    return {
        "fetched_at": fetched_at,
        "age_seconds": None if age is None else round(age, 1),
        "is_stale": age is None or age > threshold,
        "sync_window_open": is_sync_window(),
        "trade_date": meta.get("trade_date") or None,
        "mode": meta.get("mode") or None,
        "count": _to_int(meta.get("count")) or 0,
        "skipped": _to_int(meta.get("skipped")) or 0,
        "duration_ms": _to_int(meta.get("duration_ms")),
        "last_error": meta.get("last_error") or None,
        "last_error_at": _parse_dt(meta.get("last_error_at")),
    }


def get_snapshot() -> tuple[Dict[str, Any], List[dict]]:
    """
    Return (status, quotes). The parsed quotes are kept in process memory and are
    reloaded from Redis only when the snapshot version (fetched_at) changes.
    """
    global _local_version, _local_quotes

    status = get_status()
    if status["fetched_at"] is None:
        raise MarketDataUnavailable("No market snapshot is available yet.")
    version = status["fetched_at"].isoformat()

    with _local_lock:
        if _local_version != version:
            try:
                raw_values = cache.get_snapshot_values()
            except redis.RedisError as exc:
                raise _unavailable(
                    "Redis unavailable while reading the snapshot", exc
                ) from exc

            quotes: List[dict] = []
            for raw in raw_values:
                try:
                    quotes.append(json.loads(raw))
                except ValueError:
                    logger.warning("Skipping a corrupt quote in the snapshot")

            if not quotes:
                raise MarketDataUnavailable("No market snapshot is available yet.")

            quotes.sort(key=lambda quote: quote.get("symbol") or "")
            _local_quotes = quotes
            _local_version = version
        current = _local_quotes

    return status, current


def get_quote(ins_code: str) -> tuple[Dict[str, Any], Optional[dict]]:
    status = get_status()
    if status["fetched_at"] is None:
        raise MarketDataUnavailable("No market snapshot is available yet.")
    try:
        quote = cache.get_quote(ins_code)
    except redis.RedisError as exc:
        raise _unavailable("Redis unavailable while reading a quote", exc) from exc
    return status, quote


def get_labels() -> tuple[Dict[str, str], Dict[str, str]]:
    """
    Return (industry_names, security_type_names). Never raises: when the static
    data is missing or Redis fails, empty maps are returned and names stay null.
    """
    global _labels_version, _industry_names, _security_type_names
    try:
        version = cache.get_static_version()
        if version is None:
            return {}, {}
        with _local_lock:
            if _labels_version != version:
                _industry_names = cache.get_static_map(STATIC_INDUSTRY_TYPE)
                _security_type_names = cache.get_static_map(
                    settings.MARKET_SECURITY_STATIC_TYPE
                )
                _labels_version = version
            return _industry_names, _security_type_names
    except redis.RedisError:
        logger.warning("Redis unavailable while reading static data", exc_info=True)
        return {}, {}


def enrich_quotes(quotes: List[dict]) -> List[dict]:
    """Return copies of the quotes with industry and security type names added."""
    industries, security_types = get_labels()
    enriched = []
    for quote in quotes:
        security_code = quote.get("security_type_code")
        enriched.append(
            {
                **quote,
                "industry_name": industries.get(quote.get("industry_code") or ""),
                "security_type_name": (
                    None
                    if security_code is None
                    else security_types.get(str(security_code))
                ),
            }
        )
    return enriched


def _sort(quotes: List[dict], ordering: str) -> List[dict]:
    reverse = ordering.startswith("-")
    field = ordering.lstrip("-")
    present = [quote for quote in quotes if quote.get(field) is not None]
    missing = [quote for quote in quotes if quote.get(field) is None]
    present.sort(key=lambda quote: quote[field], reverse=reverse)
    return present + missing


def filter_quotes(
    quotes: List[dict],
    *,
    search: Optional[str] = None,
    symbol: Optional[str] = None,
    industry_code: Optional[str] = None,
    security_type_code: Optional[int] = None,
    ordering: str = DEFAULT_ORDERING,
) -> List[dict]:
    needle = normalize_text(search).lower() if search else ""
    exact_symbol = normalize_text(symbol) if symbol else ""
    industry = industry_code.strip() if industry_code else ""

    matched: List[dict] = []
    for quote in quotes:
        if exact_symbol and quote.get("symbol") != exact_symbol:
            continue
        if industry and quote.get("industry_code") != industry:
            continue
        if (
            security_type_code is not None
            and quote.get("security_type_code") != security_type_code
        ):
            continue
        if needle:
            in_text = (
                needle in (quote.get("symbol") or "").lower()
                or needle in (quote.get("name") or "").lower()
            )
            exact_id = needle in (
                (quote.get("isin") or "").lower(),
                quote.get("ins_code"),
            )
            if not (in_text or exact_id):
                continue
        matched.append(quote)

    return _sort(matched, ordering)


def summarize(quotes: List[dict]) -> Dict[str, Any]:
    industry_names, security_type_names = get_labels()

    def ranked(counter: Counter, names: Dict[str, str]) -> List[Dict[str, Any]]:
        ordered = sorted(counter.items(), key=lambda item: (-item[1], str(item[0])))
        return [
            {
                "code": code,
                "name": names.get("" if code is None else str(code)),
                "count": count,
            }
            for code, count in ordered
        ]

    industries = Counter(quote.get("industry_code") or "" for quote in quotes)
    security_types = Counter(quote.get("security_type_code") for quote in quotes)
    return {
        "total": len(quotes),
        "by_industry": ranked(industries, industry_names),
        "by_security_type": ranked(security_types, security_type_names),
    }