"""Sign-in and token refresh endpoints."""
from __future__ import annotations

from typing import Any

from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework_simplejwt.exceptions import InvalidToken, TokenError
from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView

from .auth import (
    VersionedTokenObtainPairSerializer,
    VersionedTokenRefreshSerializer,
    clear_refresh_cookie,
    refresh_token_from,
    set_refresh_cookie,
)


class LoginView(TokenObtainPairView):
    """Sign in: access token in the body, refresh token in the cookie."""

    throttle_scope = "auth"
    serializer_class = VersionedTokenObtainPairSerializer

    def post(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        """Move the refresh token from the body to the cookie."""
        response = super().post(request, *args, **kwargs)
        set_refresh_cookie(response, response.data.pop("refresh"))
        return response


class RefreshView(TokenRefreshView):
    """New access token for the refresh token in the cookie."""

    throttle_scope = "refresh"
    serializer_class = VersionedTokenRefreshSerializer

    def post(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        """Answer with the access token only, and renew the cookie."""
        token = refresh_token_from(request)
        if not token:
            raise InvalidToken("No refresh token.")
        serializer = self.get_serializer(data={"refresh": token})
        try:
            serializer.is_valid(raise_exception=True)
        except TokenError as exc:  # expired, revoked or forged
            raise InvalidToken(exc.args[0]) from exc
        response = Response({"access": serializer.validated_data["access"]})
        set_refresh_cookie(response, serializer.validated_data["refresh"])
        return response

    def handle_exception(self, exc: Exception) -> Response:
        """A token that no longer works is removed from the browser."""
        response = super().handle_exception(exc)
        if response.status_code == 401:
            clear_refresh_cookie(response)
        return response
