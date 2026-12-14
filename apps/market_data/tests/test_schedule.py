from datetime import datetime, timezone
from zoneinfo import ZoneInfo

import pytest

from apps.market_data import tasks
from apps.market_data.schedule import is_sync_window

TEHRAN = ZoneInfo("Asia/Tehran")


def at(day: int, hour: int, minute: int = 0) -> datetime:
    return datetime(2026, 12, day, hour, minute, tzinfo=TEHRAN)


@pytest.mark.parametrize(
    "moment, expected",
    [
        (at(14, 10), True),
        (at(14, 8, 30), True),
        (at(14, 14, 0), True),
        (at(14, 8, 29), False),
        (at(14, 14, 1), False),
        (at(17, 10), False),
        (at(18, 10), False),
        (at(19, 10), True),
    ],
)
def test_is_sync_window(moment, expected):
    assert is_sync_window(moment) is expected


def test_is_sync_window_converts_utc_to_tehran():
    assert is_sync_window(datetime(2026, 12, 14, 6, 30, tzinfo=timezone.utc)) is True
    assert is_sync_window(datetime(2026, 12, 14, 11, 0, tzinfo=timezone.utc)) is False


@pytest.fixture
def sync_calls(monkeypatch):
    calls = []

    def fake_sync():
        calls.append(1)
        return {"status": "ok", "stored": 1, "duration_ms": 1}

    monkeypatch.setattr(tasks.services, "sync_full_snapshot", fake_sync)
    return calls


def test_task_skips_outside_window_when_cache_is_warm(monkeypatch, settings, sync_calls):
    settings.MARKET_SYNC_ENFORCE_WINDOW = True
    monkeypatch.setattr(tasks, "is_sync_window", lambda: False)
    monkeypatch.setattr(tasks.cache, "snapshot_size", lambda: 10)
    tasks.sync_snapshot()
    assert sync_calls == []


def test_task_runs_inside_window(monkeypatch, settings, sync_calls):
    settings.MARKET_SYNC_ENFORCE_WINDOW = True
    monkeypatch.setattr(tasks, "is_sync_window", lambda: True)
    tasks.sync_snapshot()
    assert sync_calls == [1]


def test_task_warms_up_empty_cache_outside_window(monkeypatch, settings, sync_calls):
    settings.MARKET_SYNC_ENFORCE_WINDOW = True
    monkeypatch.setattr(tasks, "is_sync_window", lambda: False)
    monkeypatch.setattr(tasks.cache, "snapshot_size", lambda: 0)
    tasks.sync_snapshot()
    assert sync_calls == [1]


def test_task_force_ignores_window(monkeypatch, settings, sync_calls):
    settings.MARKET_SYNC_ENFORCE_WINDOW = True
    monkeypatch.setattr(tasks, "is_sync_window", lambda: False)
    monkeypatch.setattr(tasks.cache, "snapshot_size", lambda: 10)
    tasks.sync_snapshot(force=True)
    assert sync_calls == [1]