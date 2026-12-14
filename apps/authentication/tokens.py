from rest_framework_simplejwt.tokens import RefreshToken

SID_CLAIM = "sid"


def issue_token_pair(user, sid: str) -> dict:
    """
    Build a refresh/access pair that both carry the session id.
    Claims set on the refresh token are copied to the access token by simplejwt
    only for the standard ones, so the sid is set explicitly on both.
    """
    refresh = RefreshToken.for_user(user)
    refresh[SID_CLAIM] = sid

    access = refresh.access_token
    access[SID_CLAIM] = sid

    return {"access": str(access), "refresh": str(refresh)}