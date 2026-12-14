"""
Single-active-session store.

For every user exactly one session id (sid) is valid at any time.
Creating a new session overwrites the previous one, which instantly
invalidates every token that was issued with the old sid.
"""
import uuid
from typing import Optional

import redis
from django.conf import settings

_client: Optional[redis.Redis] = None


def _get_client() -> redis.Redis:
    global _client
    if _client is None:
        _client = redis.Redis.from_url(
            settings.REDIS_URL,
            decode_responses=True,
            socket_connect_timeout=2,
            socket_timeout=2,
        )
    return _client


def _key(user_id: int) -> str:
    return f"auth:active_sid:{user_id}"


def create_session(user_id: int) -> str:
    """Create a new session id and make it the only active one for the user."""
    sid = uuid.uuid4().hex
    # TTL equals the refresh token lifetime, so stale keys clean themselves up.
    ttl = int(settings.SIMPLE_JWT["REFRESH_TOKEN_LIFETIME"].total_seconds())
    _get_client().set(_key(user_id), sid, ex=ttl)
    return sid


def get_active_sid(user_id: int) -> Optional[str]:
    return _get_client().get(_key(user_id))


def is_active(user_id: int, sid: str) -> bool:
    active = get_active_sid(user_id)
    return active is not None and active == sid


def revoke_session(user_id: int) -> None:
    _get_client().delete(_key(user_id))