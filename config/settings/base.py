from pathlib import Path
from datetime import timedelta

import environ

BASE_DIR = Path(__file__).resolve().parent.parent.parent

env = environ.Env()
environ.Env.read_env(BASE_DIR / ".env")

SECRET_KEY = env("SECRET_KEY")
DEBUG = False
ALLOWED_HOSTS = env.list("ALLOWED_HOSTS", default=[])

DJANGO_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
]

THIRD_PARTY_APPS = [
    "rest_framework",
    "drf_spectacular",
]

LOCAL_APPS = [
    "apps.common",
    "apps.users",
    "apps.authentication",
    "apps.market_data",
]

AUTH_USER_MODEL = "users.User"

REST_FRAMEWORK = {
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
    # Every endpoint requires a valid JWT unless it explicitly opts out.
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "apps.authentication.authentication.SingleSessionJWTAuthentication",
    ],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
}

SIMPLE_JWT = {
    "ACCESS_TOKEN_LIFETIME": timedelta(minutes=15),
    "REFRESH_TOKEN_LIFETIME": timedelta(days=7),
    "ROTATE_REFRESH_TOKENS": False,
    "UPDATE_LAST_LOGIN": True,
    "AUTH_HEADER_TYPES": ("Bearer",),
    "SIGNING_KEY": SECRET_KEY,
}

SPECTACULAR_SETTINGS = {
    "TITLE": "Market Data API",
    "DESCRIPTION": "Authentication and stock market data ingestion API.",
    "VERSION": "1.0.0",
    "SERVE_INCLUDE_SCHEMA": False,
    "COMPONENT_SPLIT_REQUEST": True,
    # Swagger "Authorize" button for Bearer JWT
    "SECURITY": [{"bearerAuth": []}],
    "APPEND_COMPONENTS": {
        "securitySchemes": {
            "bearerAuth": {
                "type": "http",
                "scheme": "bearer",
                "bearerFormat": "JWT",
            }
        }
    },
}

INSTALLED_APPS = DJANGO_APPS + THIRD_PARTY_APPS + LOCAL_APPS

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": env("POSTGRES_DB"),
        "USER": env("POSTGRES_USER"),
        "PASSWORD": env("POSTGRES_PASSWORD"),
        "HOST": env("POSTGRES_HOST", default="db"),
        "PORT": env("POSTGRES_PORT", default="5432"),
        "CONN_MAX_AGE": env.int("DB_CONN_MAX_AGE", default=60),
    }
}

REDIS_URL = env("REDIS_URL", default="redis://redis:6379/0")

CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.redis.RedisCache",
        "LOCATION": REDIS_URL,
    }
}

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE = "en-us"
TIME_ZONE = "UTC"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

CELERY_BROKER_URL = env("CELERY_BROKER_URL", default="redis://redis:6379/1")
CELERY_RESULT_BACKEND = env("CELERY_RESULT_BACKEND", default="redis://redis:6379/2")

CELERY_ACCEPT_CONTENT = ["json"]
CELERY_TASK_SERIALIZER = "json"
CELERY_RESULT_SERIALIZER = "json"
CELERY_TIMEZONE = TIME_ZONE
CELERY_ENABLE_UTC = True

CELERY_TASK_TRACK_STARTED = True
CELERY_TASK_TIME_LIMIT = 60
CELERY_TASK_SOFT_TIME_LIMIT = 50
CELERY_TASK_ACKS_LATE = True
CELERY_WORKER_PREFETCH_MULTIPLIER = 1
CELERY_RESULT_EXPIRES = 3600
CELERY_BROKER_CONNECTION_RETRY_ON_STARTUP = True
CELERY_BROKER_TRANSPORT_OPTIONS = {"visibility_timeout": 3600}

MARKET_TIMEZONE = "Asia/Tehran"
MARKET_TRADING_WEEKDAYS = [5, 6, 0, 1, 2]
MARKET_SYNC_START = env("MARKET_SYNC_START", default="08:30")
MARKET_SYNC_END = env("MARKET_SYNC_END", default="18:00")
MARKET_ARCHIVE_TIME = env("MARKET_ARCHIVE_TIME", default="18:01")
MARKET_SYNC_ENFORCE_WINDOW = env.bool("MARKET_SYNC_ENFORCE_WINDOW", default=True)
MARKET_SYNC_INTERVAL_SECONDS = env.float("MARKET_SYNC_INTERVAL_SECONDS", default=20.0)
MARKET_STATIC_REFRESH_SECONDS = env.int(
    "MARKET_STATIC_REFRESH_SECONDS", default=24 * 60 * 60
)
# Name of the static data "type" that holds security type names.
# Leave empty until you know it (see the sync_static output).
MARKET_SECURITY_STATIC_TYPE = env("MARKET_SECURITY_STATIC_TYPE", default="")

CELERY_BEAT_SCHEDULE = {
    "common-heartbeat": {
        "task": "common.heartbeat",
        "schedule": 20.0,
    },
    "market-data-sync-snapshot": {
        "task": "market_data.sync_snapshot",
        "schedule": MARKET_SYNC_INTERVAL_SECONDS,
        "options": {"expires": max(MARKET_SYNC_INTERVAL_SECONDS - 2, 1)},
    },
    "market-data-sync-static": {
        "task": "market_data.sync_static_data",
        "schedule": MARKET_STATIC_REFRESH_SECONDS,
    },
    "market-data-archive-eod": {
        "task": "market_data.archive_end_of_day",
        "schedule": 60.0,
        "options": {"expires": 55},
    },
}

TSETMC_MARKET_WATCH_URL = env(
    "TSETMC_MARKET_WATCH_URL",
    default="https://cdn.tsetmc.com/api/ClosingPrice/GetMarketWatch",
)
TSETMC_STATIC_DATA_URL = env(
    "TSETMC_STATIC_DATA_URL",
    default="https://cdn.tsetmc.com/api/StaticData/GetStaticData",
)
TSETMC_CONNECT_TIMEOUT = env.float("TSETMC_CONNECT_TIMEOUT", default=5.0)
TSETMC_READ_TIMEOUT = env.float("TSETMC_READ_TIMEOUT", default=20.0)
TSETMC_WITH_BEST_LIMITS = env.bool("TSETMC_WITH_BEST_LIMITS", default=False)
TSETMC_PAPER_TYPES = [1, 2, 3, 4, 5, 6, 7, 8, 9]