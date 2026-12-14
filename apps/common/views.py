import logging
import time

from django.core.cache import cache
from django.db import connection
from drf_spectacular.utils import extend_schema, inline_serializer
from rest_framework import serializers, status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from config.celery import app as celery_app

from .tasks import HEARTBEAT_CACHE_KEY

logger = logging.getLogger(__name__)

HEALTH_CACHE_KEY = "health:ping"
HEARTBEAT_MAX_AGE_SECONDS = 60


def check_database() -> bool:
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
            cursor.fetchone()
        return True
    except Exception:
        logger.exception("Database health check failed")
        return False


def check_cache() -> bool:
    try:
        cache.set(HEALTH_CACHE_KEY, "pong", timeout=5)
        return cache.get(HEALTH_CACHE_KEY) == "pong"
    except Exception:
        logger.exception("Cache health check failed")
        return False


def check_broker() -> bool:
    try:
        with celery_app.connection_for_write() as conn:
            conn.ensure_connection(max_retries=1, timeout=2)
        return True
    except Exception:
        logger.exception("Broker health check failed")
        return False


def check_worker() -> bool:
    """
    Verifies the whole chain: beat schedules -> broker -> worker executes ->
    heartbeat timestamp lands in cache and is fresh.
    """
    try:
        last_beat = cache.get(HEARTBEAT_CACHE_KEY)
        if last_beat is None:
            return False
        return (time.time() - float(last_beat)) <= HEARTBEAT_MAX_AGE_SECONDS
    except Exception:
        logger.exception("Worker health check failed")
        return False


class HealthCheckView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    @extend_schema(
        tags=["System"],
        summary="Service health check",
        description=(
            "Returns 200 when all dependencies are reachable, otherwise 503. "
            "The worker check passes only if beat and worker are both alive."
        ),
        responses={
            200: inline_serializer(
                name="HealthOk",
                fields={
                    "status": serializers.CharField(),
                    "checks": serializers.DictField(child=serializers.CharField()),
                },
            ),
            503: inline_serializer(
                name="HealthDegraded",
                fields={
                    "status": serializers.CharField(),
                    "checks": serializers.DictField(child=serializers.CharField()),
                },
            ),
        },
    )
    def get(self, request):
        checks = {
            "database": "ok" if check_database() else "down",
            "cache": "ok" if check_cache() else "down",
            "broker": "ok" if check_broker() else "down",
            "worker": "ok" if check_worker() else "down",
        }
        healthy = all(value == "ok" for value in checks.values())
        return Response(
            {"status": "ok" if healthy else "degraded", "checks": checks},
            status=status.HTTP_200_OK if healthy else status.HTTP_503_SERVICE_UNAVAILABLE,
        )