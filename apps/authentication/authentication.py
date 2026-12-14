import logging

from rest_framework.exceptions import AuthenticationFailed
from rest_framework_simplejwt.authentication import JWTAuthentication

from . import session_store
from .tokens import SID_CLAIM

logger = logging.getLogger(__name__)


class SingleSessionJWTAuthentication(JWTAuthentication):
    """
    Standard JWT validation + a check that the token's sid is the user's
    currently active session. Fail-closed if the session store is unreachable.
    """

    def get_user(self, validated_token):
        user = super().get_user(validated_token)

        sid = validated_token.get(SID_CLAIM)
        if not sid:
            raise AuthenticationFailed("Token has no session.", code="session_missing")

        try:
            active = session_store.is_active(user.pk, sid)
        except Exception:
            logger.exception("Session store unavailable")
            raise AuthenticationFailed(
                "Authentication service unavailable.", code="session_store_down"
            )

        if not active:
            raise AuthenticationFailed(
                "Session has been terminated.", code="session_revoked"
            )

        return user