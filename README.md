# Market Data API

A Django REST service that pulls **near real-time** stock market data from TSETMC, keeps the latest state in Redis, serves it through a secured (JWT) API, and persists each day's final state in PostgreSQL.

## Table of contents

- [Features](#features)
- [Architecture and data flow](#architecture-and-data-flow)
- [Market schedule and end of day](#market-schedule-and-end-of-day)
- [Implementation status](#implementation-status)
- [Project structure](#project-structure)
- [Quick start](#quick-start)
- [Configuration](#configuration)
- [API](#api)
- [Authentication](#authentication)
- [Stored data](#stored-data)
- [Testing](#testing)
- [Operational notes](#operational-notes)

## Features

- Username and password login with **JWT**. Every endpoint except health and login requires a token.
- **One active session per user**: logging in from a second device revokes the previous session immediately, without waiting for the access token to expire.
- A full market snapshot is fetched every 20 seconds by Celery and Celery Beat.
- Redis cache with atomic snapshot publication, so readers never see a half-written state.
- Read API with filtering, search, ordering and pagination that **never calls TSETMC directly**.
- Swagger and Redoc documentation via `drf-spectacular`.
- Runs with Docker Compose.

## Architecture and data flow

```
Celery Beat (every 20 seconds)
        │
        ▼
 sync_snapshot ──► inside the market window? ──no──► exits without sending any request
        │ yes
        ▼
 TSETMC client ──► parser ──► Redis (atomic snapshot)
                                  │
                                  ▼
          API (JWT) ◄── selectors (read from cache)

 End of day ──► persist the day's final state ──► PostgreSQL
```

- **Redis** has three roles: live cache and session store (db0), message broker (db1), result backend (db2).
- **PostgreSQL** stores only each day's final data, not every poll.
- Code layering: `views` (input/output), `services` (write logic), `selectors` (read logic).

## Market schedule and end of day

Celery Beat always triggers the task every 20 seconds, but the task itself decides whether to send a request:

| Situation | Behavior |
|---|---|
| Trading day (Saturday to Wednesday) and inside the `MARKET_SYNC_START` to `MARKET_SYNC_END` window, Tehran time | A full snapshot is fetched from TSETMC and atomically replaces the one in Redis |
| **After the window ends** | **No more requests are sent to TSETMC.** This moment marks the end of the trading day, and the cache keeps the last state of the day |
| Thursday, Friday, or before the window starts | No request is sent |
| The cache is empty (for example right after the first deploy) | One warm-up sync runs even outside the window so the API has data to serve |

**End of day and PostgreSQL storage:**

- After the window ends, the final state of every instrument for that day is saved to **PostgreSQL**. Volume, value and trade count are cumulative daily figures, so the last value of the day is the day's total.
- Persistence is **idempotent**: there is a unique constraint on `(instrument, trade_date)`, so running the job again never creates duplicates.
- Instruments with no trades that day are not stored. If the whole market had zero trades (an official holiday), nothing is written.
- The end-of-day job does not rely on the cache contents, so a Redis reset in the middle of the day cannot cause data loss.

> The default window in code is `08:30` to `14:00`. Funds keep trading until after 14:40, so set `MARKET_SYNC_END` to `15:30` in a real environment.

## Implementation status

| Area | Status |
|---|---|
| Project skeleton, per-environment settings, Docker | Done |
| Health check (database, cache, broker, worker) | Done |
| JWT authentication with single-device sessions | Done |
| Celery, Beat and Redis | Done |
| Fetching the TSETMC snapshot and storing it in Redis | Done |
| 20-second schedule and market window | Done |
| Cache read endpoints | Done |
| Database models (`IndustryGroup`, `SecurityType`, `Instrument`, `DailyPrice`) | In progress |
| End-of-day job and PostgreSQL storage | In progress |
| `docker-compose.prod.yml` with gunicorn and nginx | Planned |

## Project structure

```
project_root/
├── config/                  # settings (base/local/production/test), urls, celery
├── apps/
│   ├── common/              # health check, pagination, shared utilities
│   ├── users/               # custom User model
│   ├── authentication/      # JWT, single-session store, login/refresh/logout
│   └── market_data/
│       ├── clients/         # HTTP client for TSETMC
│       ├── ingestion/       # parsing and normalization
│       ├── cache.py         # Redis snapshot read/write
│       ├── schedule.py      # market window logic
│       ├── selectors.py     # read side (API)
│       ├── services.py      # sync logic
│       ├── tasks.py         # Celery tasks
│       ├── serializers.py
│       ├── views.py
│       └── urls.py
├── api/
│   ├── v1/urls.py           # aggregates app urls under /api/v1/
│   └── docs.py              # schema, Swagger, Redoc
├── deployment/
│   ├── docker/django/Dockerfile
│   ├── scripts/             # entrypoint, heartbeat check
│   └── docker-compose.yaml
├── requirements/            # base, local, production
├── .env.example
├── manage.py
└── pytest.ini
```

## Quick start

Prerequisites: Docker and Docker Compose.

```bash
cp .env.example .env
docker compose -f deployment/docker-compose.yaml up --build -d
docker compose -f deployment/docker-compose.yaml ps
```

Create a user:

```bash
docker compose -f deployment/docker-compose.yaml exec web python manage.py createsuperuser
```

Fetch the first snapshot manually:

```bash
docker compose -f deployment/docker-compose.yaml exec web python manage.py sync_snapshot
```

URLs:

| URL | Purpose |
|---|---|
| `http://localhost:8000/api/v1/health/` | Service health (no token) |
| `http://localhost:8000/api/docs/` | Swagger |
| `http://localhost:8000/api/redoc/` | Redoc |

If package downloads fail during the build (a network error from `apt`), note that the code is mounted with `..:/app`, so restarting the services is usually enough and no rebuild is needed.

## Configuration

| Variable | Default | Description |
|---|---|---|
| `SECRET_KEY` | | Required |
| `ALLOWED_HOSTS` | empty | Allowed hosts, comma separated |
| `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD` | | Required |
| `POSTGRES_HOST`, `POSTGRES_PORT` | `db`, `5432` | |
| `REDIS_URL` | `redis://redis:6379/0` | Cache and sessions |
| `CELERY_BROKER_URL` | `redis://redis:6379/1` | |
| `CELERY_RESULT_BACKEND` | `redis://redis:6379/2` | |
| `MARKET_SYNC_START` | `08:30` | Start of the sync window (Tehran time) |
| `MARKET_SYNC_END` | `14:00` | End of the sync window and start of "end of day" |
| `MARKET_SYNC_ENFORCE_WINDOW` | `true` | Set to `false` to ignore the window (for testing) |
| `MARKET_SYNC_INTERVAL_SECONDS` | `20` | How often Beat sends the task |
| `TSETMC_MARKET_WATCH_URL` | official API URL | |
| `TSETMC_CONNECT_TIMEOUT`, `TSETMC_READ_TIMEOUT` | `5`, `20` | Seconds |
| `TSETMC_WITH_BEST_LIMITS` | `false` | Request the order book (not used by the parser) |

The trading weekdays (Saturday to Wednesday) are defined in `MARKET_TRADING_WEEKDAYS` inside `config/settings/base.py`.

## API

All paths are prefixed with `/api/v1/`.

| Method and path | Description | Auth |
|---|---|---|
| `GET /health/` | Database, cache, broker and worker health | No |
| `POST /auth/login/` | Get access and refresh tokens | No |
| `POST /auth/refresh/` | Get a new token pair | No |
| `POST /auth/logout/` | Revoke the active session | Yes |
| `GET /auth/me/` | Current user info | Yes |
| `GET /market/status/` | Last sync time, data age, instrument count, last error | Yes |
| `GET /market/summary/` | Instrument counts by industry code and security type code | Yes |
| `GET /market/quotes/` | Quotes with filtering, search, ordering and pagination | Yes |
| `GET /market/quotes/{ins_code}/` | Details of one instrument | Yes |

Query parameters of `GET /market/quotes/`:

| Parameter | Description |
|---|---|
| `search` | Part of the symbol or name, or an exact ISIN or `ins_code` (Arabic and Persian letter variants are treated as equal) |
| `symbol` | Exact symbol |
| `industry_code` | Industry code |
| `security_type_code` | Security type code |
| `ordering` | For example `-value` or `volume` (default `-value`) |
| `page`, `page_size` | Page number and page size (default 50, maximum 500) |

Every response contains a `meta` block with `fetched_at`, `age_seconds` and `is_stale`. Outside market hours `is_stale=true` is expected. If the cache is empty, the data endpoints return `503`.

Example:

```bash
TOKEN=$(curl -s -X POST localhost:8000/api/v1/auth/login/ \
  -H "Content-Type: application/json" \
  -d '{"username":"USER","password":"PASSWORD"}' \
  | python3 -c "import sys,json; print(json.load(sys.stdin)['access'])")

curl -s "localhost:8000/api/v1/market/quotes/?industry_code=34&ordering=-trade_count&page_size=10" \
  -H "Authorization: Bearer $TOKEN"
```

## Authentication

- Every login creates a new session id (`sid`) and stores it in Redis as the user's only active session. Both the access and refresh tokens carry this `sid`.
- On every request, the token's `sid` is compared with the value in Redis. A mismatch returns `401`.
- If Redis is unreachable, the system **fails closed** and rejects requests.
- Token lifetimes: access 15 minutes, refresh 7 days.
- Because only one session is active at a time, logging in with curl invalidates the Swagger token and vice versa.

## Stored data

All prices are in **rials**.

| Field | Meaning |
|---|---|
| `ins_code` | Internal TSETMC code, unique and stable (primary key) |
| `isin` | Standard 12-character security identifier |
| `symbol`, `name` | Trading symbol and full name |
| `industry_code`, `security_type_code` | Industry code and security type code (names will come from reference tables) |
| `volume`, `value`, `trade_count` | Volume, value (rials) and number of trades; all three are cumulative daily figures |
| `first_price` | Price of the first trade of the day (open) |
| `high_price`, `low_price` | Highest and lowest traded price of the day |
| `last_price` | Price of the last trade |
| `close_price` | Closing price (volume-weighted average of the day's trades; not the same as `last_price`) |
| `yesterday_close` | Previous day's closing price |
| `last_trade_time` | Time of the instrument's last trade |

TSETMC does not return the trading date in its response. `trade_date` is derived from Tehran time at fetch time, and `received_at` is the fetch timestamp.

## Testing

```bash
docker compose -f deployment/docker-compose.yaml exec web pytest -q
```

Tests use in-memory SQLite and a fake cache and session store, so they need neither Redis nor Postgres.

## Operational notes

- **IP blocking:** TSETMC may block IP addresses outside Iran. If `sync_snapshot` ends with `TsetmcRequestError`, first check that the server can reach `cdn.tsetmc.com`.
- **Logs:**

  ```bash
  docker compose -f deployment/docker-compose.yaml logs -f celery_worker
  docker compose -f deployment/docker-compose.yaml logs -f celery_beat
  ```

- **Inspecting the cache:**

  ```bash
  docker compose -f deployment/docker-compose.yaml exec redis redis-cli HLEN md:snapshot
  docker compose -f deployment/docker-compose.yaml exec redis redis-cli HGETALL md:meta
  ```

- **Restart after code changes:** unlike `runserver`, the worker and beat do not reload on code changes:

  ```bash
  docker compose -f deployment/docker-compose.yaml restart celery_worker celery_beat
  ```

- **Redis persistence:** `appendonly yes` is enabled so a Redis restart does not wipe all sessions. The cache holds only live data; PostgreSQL is the source of truth for daily history.