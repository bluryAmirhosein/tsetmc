import logging

from django.contrib.auth import authenticate, get_user_model
from rest_framework.exceptions import AuthenticationFailed
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.tokens import RefreshToken

from .. import session_store
from ..tokens import SID_CLAIM, issue_token_pair

logger = logging.getLogger(__name__)
User = get_user_model()


def login(*, username: str, password: str) -> dict:
    user = authenticate(username=username, password=password)
    if user is None or not user.is_active:
        raise AuthenticationFailed("Invalid username or password.")

    # Overwrites the previous sid -> any older session dies immediately.
    sid = session_store.create_session(user.pk)
    return issue_token_pair(user, sid)


def refresh(*, refresh_token: str) -> dict:
    """
    Rotate tokens. The sid is kept (same session), only new tokens are issued.
    A refresh token from a kicked-out session is rejected.
    """
    try:
        old = RefreshToken(refresh_token)
    except TokenError:
        raise AuthenticationFailed("Invalid or expired refresh token.")

    user_id = old.get("user_id")
    sid = old.get(SID_CLAIM)
    if not user_id or not sid:
        raise AuthenticationFailed("Invalid refresh token.")

    try:
        active = session_store.is_active(user_id, sid)
    except Exception:
        logger.exception("Session store unavailable")
        raise AuthenticationFailed("Authentication service unavailable.")

    if not active:
        raise AuthenticationFailed("Session has been terminated.")

    try:
        user = User.objects.get(pk=user_id, is_active=True)
    except User.DoesNotExist:
        raise AuthenticationFailed("User not found.")

    return issue_token_pair(user, sid)


def logout(*, user) -> None:
    session_store.revoke_session(user.pk)