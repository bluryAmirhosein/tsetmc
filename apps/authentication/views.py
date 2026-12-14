from drf_spectacular.utils import extend_schema, inline_serializer
from rest_framework import serializers, status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .serializers import (
    DetailSerializer,
    LoginSerializer,
    RefreshSerializer,
    TokenPairSerializer,
)
from .services import auth_service


class LoginView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    @extend_schema(
        tags=["Auth"],
        summary="Login with username and password",
        description=(
            "Returns an access/refresh pair. Logging in invalidates any "
            "previously active session of the same user immediately."
        ),
        request=LoginSerializer,
        responses={200: TokenPairSerializer, 401: DetailSerializer},
    )
    def post(self, request):
        serializer = LoginSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        tokens = auth_service.login(**serializer.validated_data)
        return Response(tokens, status=status.HTTP_200_OK)


class RefreshView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    @extend_schema(
        tags=["Auth"],
        summary="Refresh the token pair",
        request=RefreshSerializer,
        responses={200: TokenPairSerializer, 401: DetailSerializer},
    )
    def post(self, request):
        serializer = RefreshSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        tokens = auth_service.refresh(
            refresh_token=serializer.validated_data["refresh"]
        )
        return Response(tokens, status=status.HTTP_200_OK)


class LogoutView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        tags=["Auth"],
        summary="Logout and revoke the active session",
        request=None,
        responses={200: DetailSerializer, 401: DetailSerializer},
    )
    def post(self, request):
        auth_service.logout(user=request.user)
        return Response({"detail": "Logged out."}, status=status.HTTP_200_OK)


class MeView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        tags=["Auth"],
        summary="Current user info (also useful to verify the session is alive)",
        responses={
            200: inline_serializer(
                name="Me",
                fields={
                    "id": serializers.IntegerField(),
                    "username": serializers.CharField(),
                },
            ),
            401: DetailSerializer,
        },
    )
    def get(self, request):
        return Response({"id": request.user.pk, "username": request.user.username})