import contextlib
import json
import logging
import uuid
from dataclasses import asdict
from datetime import datetime, timezone
from typing import Any, Dict, Iterable, List, Mapping, Optional

import redis
from django.conf import settings
from redis.lock import Lock

from .ingestion.parsers import MarketQuote

logger = logging.getLogger(__name__)

SNAPSHOT_KEY = "md:snapshot"
META_KEY = "md:meta"
SYNC_LOCK_KEY = "md:lock:sync"
SYNC_LOCK_TTL_SECONDS = 45
WRITE_CHUNK_SIZE = 1000

STATIC_TYPES_KEY = "md:static:types"
STATIC_KEY_PREFIX = "md:static:type:"
STATIC_META_KEY = "md:static:meta"
STATIC_LOCK_KEY = "md:lock:static"
STATIC_LOCK_TTL_SECONDS = 60
STATIC_RETRY_KEY = "md:static:retry"

_client: Optional[redis.Redis] = None


def get_client() -> redis.Redis:
    global _client
    if _client is None:
        _client = redis.Redis.from_url(
            settings.REDIS_URL,
            decode_responses=True,
            socket_connect_timeout=2,
            socket_timeout=5,
        )
    return _client


def new_sync_lock() -> Lock:
    return get_client().lock(SYNC_LOCK_KEY, timeout=SYNC_LOCK_TTL_SECONDS)


def _dump(quote: MarketQuote) -> str:
    return json.dumps(asdict(quote), ensure_ascii=False, separators=(",", ":"))


def replace_snapshot(quotes: Iterable[MarketQuote], meta: Mapping[str, Any]) -> int:
    """
    Replace the whole snapshot atomically: build a temporary hash, then RENAME
    it over the live key inside one transaction so readers never see a partial state.
    """
    items: Dict[str, str] = {quote.ins_code: _dump(quote) for quote in quotes}
    if not items:
        raise ValueError("Refusing to replace the snapshot with an empty one.")

    client = get_client()
    tmp_key = f"{SNAPSHOT_KEY}:tmp:{uuid.uuid4().hex}"
    keys = list(items)

    pipe = client.pipeline(transaction=True)
    for start in range(0, len(keys), WRITE_CHUNK_SIZE):
        chunk = {key: items[key] for key in keys[start : start + WRITE_CHUNK_SIZE]}
        pipe.hset(tmp_key, mapping=chunk)
    pipe.rename(tmp_key, SNAPSHOT_KEY)
    pipe.hset(META_KEY, mapping={key: str(value) for key, value in meta.items()})
    pipe.hdel(META_KEY, "last_error", "last_error_at")

    try:
        pipe.execute()
    except redis.RedisError:
        with contextlib.suppress(redis.RedisError):
            client.delete(tmp_key)
        raise

    return len(items)


def record_error(message: str) -> None:
    """Best effort: remember the last sync error without touching the snapshot."""
    with contextlib.suppress(redis.RedisError):
        get_client().hset(
            META_KEY,
            mapping={
                "last_error": message[:500],
                "last_error_at": datetime.now(timezone.utc).isoformat(),
            },
        )


def get_meta() -> Dict[str, str]:
    return get_client().hgetall(META_KEY)


def snapshot_size() -> int:
    return int(get_client().hlen(SNAPSHOT_KEY))


def get_snapshot_values() -> List[str]:
    """Return every stored quote as its raw JSON string."""
    return get_client().hvals(SNAPSHOT_KEY)


def get_quote(ins_code: str) -> Optional[dict]:
    raw = get_client().hget(SNAPSHOT_KEY, ins_code)
    return json.loads(raw) if raw else None


# ---------------------------------------------------------------- static data


def _static_key(type_name: str) -> str:
    return f"{STATIC_KEY_PREFIX}{type_name}"


def new_static_lock() -> Lock:
    return get_client().lock(STATIC_LOCK_KEY, timeout=STATIC_LOCK_TTL_SECONDS)


def replace_static(
    maps: Mapping[str, Mapping[str, str]], meta: Mapping[str, Any]
) -> Dict[str, int]:
    """Replace every static mapping (one hash per type) in one transaction."""
    if not maps:
        raise ValueError("Refusing to store empty static data.")

    client = get_client()
    stale_types = client.smembers(STATIC_TYPES_KEY) - set(maps)

    pipe = client.pipeline(transaction=True)
    for type_name in stale_types:
        pipe.delete(_static_key(type_name))
    pipe.delete(STATIC_TYPES_KEY)
    for type_name, values in maps.items():
        key = _static_key(type_name)
        pipe.delete(key)
        pipe.hset(key, mapping=dict(values))
    pipe.sadd(STATIC_TYPES_KEY, *maps)
    pipe.hset(STATIC_META_KEY, mapping={k: str(v) for k, v in meta.items()})
    pipe.execute()
    return {type_name: len(values) for type_name, values in maps.items()}


def get_static_version() -> Optional[str]:
    return get_client().hget(STATIC_META_KEY, "fetched_at")


def get_static_map(type_name: str) -> Dict[str, str]:
    if not type_name:
        return {}
    return get_client().hgetall(_static_key(type_name))


def claim_static_retry(ttl_seconds: int = 600) -> bool:
    """True if this caller may schedule a static data sync now (rate limited)."""
    return bool(get_client().set(STATIC_RETRY_KEY, "1", nx=True, ex=ttl_seconds))