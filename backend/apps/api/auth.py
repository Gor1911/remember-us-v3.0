"""JWT sign-in: revocable tokens, a second factor for administrators, refresh token in a cookie.

Every token carries ``tv`` (the user's ``token_version`` when it was issued). Raising the
version (password reset, account deletion) invalidates all access and refresh tokens of
that user at once, including rotated refresh tokens the blacklist never saw.
Tokens issued before this claim existed count as version 0.

Administrators also need a code from an authenticator app; their tokens carry ``otp``.

The browser keeps the refresh token in an HttpOnly cookie that only the auth endpoints receive,
so page scripts never see it. The access token is returned in the body.

DRF loads this module while it starts: no view classes here (see auth_views).
"""
from __future__ import annotations

import time
from typing import Any

from axes.handlers.proxy import AxesProxyHandler
from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.signals import user_logged_in
from django.db import transaction
from django_otp import devices_for_user, match_token
from rest_framework import serializers
from rest_framework.exceptions import (
    APIException,
    AuthenticationFailed,
    PermissionDenied,
    Throttled,
)
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework_simplejwt.authentication import JWTAuthentication
from rest_framework_simplejwt.exceptions import AuthenticationFailed as TokenAuthenticationFailed
from rest_framework_simplejwt.exceptions import InvalidToken
from rest_framework_simplejwt.serializers import (
    TokenObtainPairSerializer,
    TokenObtainSerializer,
    TokenRefreshSerializer,
)
from rest_framework_simplejwt.settings import api_settings
from rest_framework_simplejwt.tokens import RefreshToken, Token

TOKEN_VERSION_CLAIM = "tv"
OTP_CLAIM = "otp"
REFRESH_COOKIE = "eol_refresh"
REFRESH_COOKIE_PATH = "/api/v1/auth/"


class OtpRequired(APIException):
    """401: the password is right, a code is needed too."""

    status_code = 401
    default_detail = "Enter the code from your authenticator app."
    default_code = "otp_required"


class OtpInvalid(APIException):
    """401: wrong, expired or already used code."""

    status_code = 401
    default_detail = "That code didn't work. Wait for the next one and try again."
    default_code = "otp_invalid"


class OtpNotSetUp(APIException):
    """403: an administrator without an authenticator app."""

    status_code = 403
    default_detail = "Two-step sign-in is not set up for this account yet."
    default_code = "otp_not_set_up"


def needs_second_factor(user: Any) -> bool:
    """Accounts that see every memorial sign in with a code."""
    return settings.ADMIN_OTP_REQUIRED and (user.is_admin or user.is_staff)


def token_is_current(token: Token, user: Any) -> bool:
    """True for the user's current token version, and with a code where one is needed."""
    if int(token.get(TOKEN_VERSION_CLAIM, 0)) != user.token_version:
        return False
    return bool(token.get(OTP_CLAIM)) or not needs_second_factor(user)


# --- Cookie ---


def set_refresh_cookie(response: Response, token: str) -> None:
    """Hand the refresh token to the browser, out of reach of scripts and of other sites."""
    response.set_cookie(
        REFRESH_COOKIE,
        token,
        max_age=int(api_settings.REFRESH_TOKEN_LIFETIME.total_seconds()),
        path=REFRESH_COOKIE_PATH,
        secure=settings.SESSION_COOKIE_SECURE,
        httponly=True,
        samesite="Strict",
    )


def clear_refresh_cookie(response: Response) -> None:
    """Forget the refresh token."""
    response.delete_cookie(REFRESH_COOKIE, path=REFRESH_COOKIE_PATH, samesite="Strict")


def refresh_token_from(request: Request) -> str | None:
    """The refresh token of this request: from the body, else from the cookie.

    The body is how a browser hands over a token stored before the cookie existed.
    The cookie counts only for our own pages: a request from another origin is refused.
    """
    sent = request.data.get("refresh") if hasattr(request.data, "get") else None
    if isinstance(sent, str) and sent:
        return sent
    cookie = request.COOKIES.get(REFRESH_COOKIE)
    origin = request.headers.get("Origin")
    if cookie and origin and not getattr(settings, "CORS_ALLOW_ALL_ORIGINS", False):
        own = f"{request.scheme}://{request.get_host()}"
        if origin != own and origin not in settings.CORS_ALLOWED_ORIGINS:
            raise PermissionDenied("Request from another site.")
    return cookie


# --- Serializers ---


class VersionedTokenObtainPairSerializer(TokenObtainPairSerializer):
    """Login: password, then a code for administrators, then the tokens."""

    otp = serializers.CharField(required=False, allow_blank=True, write_only=True, max_length=16)

    def validate(self, attrs: dict[str, Any]) -> dict[str, str]:
        """Issue tokens only after every factor has been checked."""
        request = self.context["request"]._request
        try:
            TokenObtainSerializer.validate(self, attrs)
        except AuthenticationFailed:
            credentials = {self.username_field: attrs[self.username_field]}
            if AxesProxyHandler.is_locked(request, credentials):
                raise Throttled(detail="Too many attempts. Please try again later.") from None
            raise
        verified = False
        if needs_second_factor(self.user):
            self._check_code(attrs.get("otp", "").replace(" ", ""))
            verified = True
        # Resets the failure counter, writes the sign-in log and updates last_login.
        user_logged_in.send(sender=type(self.user), request=request, user=self.user)
        refresh = self.get_token(self.user)
        if verified:
            refresh[OTP_CLAIM] = True
        return {"refresh": str(refresh), "access": str(refresh.access_token)}

    def _check_code(self, code: str) -> None:
        if not any(devices_for_user(self.user)):
            raise OtpNotSetUp()
        if not code:
            raise OtpRequired()
        with transaction.atomic():
            device = match_token(self.user, code)
        if device is None:
            raise OtpInvalid()

    @classmethod
    def get_token(cls, user: Any) -> Token:
        """Issue a refresh token carrying the token version."""
        token = super().get_token(user)
        token[TOKEN_VERSION_CLAIM] = user.token_version
        return token


class VersionedTokenRefreshSerializer(TokenRefreshSerializer):
    """Refresh: refuses tokens of deleted/deactivated users and of an old token version."""

    def validate(self, attrs: dict[str, Any]) -> dict[str, str]:
        """Check the owner of the refresh token; replace the token itself once a day.

        A page load needs a new access token, and one that is interrupted never receives a
        replaced refresh token. Replacing it on every call would sign people out.
        """
        refresh = RefreshToken(attrs["refresh"])  # signature, expiry, blacklist
        user_id = refresh.get(api_settings.USER_ID_CLAIM)
        user = (
            get_user_model()
            .objects.filter(**{api_settings.USER_ID_FIELD: user_id})
            .only("id", "is_active", "is_deleted", "token_version", "role", "is_staff")
            .first()
        )
        if user is None or not user.is_active or user.is_deleted or not token_is_current(refresh, user):
            raise InvalidToken("Token is no longer valid.")
        age = time.time() - refresh["iat"]
        if age < settings.REFRESH_TOKEN_ROTATE_AFTER.total_seconds():
            return {"access": str(refresh.access_token), "refresh": attrs["refresh"]}
        return super().validate(attrs)


class VersionedJWTAuthentication(JWTAuthentication):
    """Bearer auth that also rejects access tokens of an old token version."""

    def get_user(self, validated_token: Token) -> Any:
        """Resolve the user, then compare token versions."""
        user = super().get_user(validated_token)
        if not token_is_current(validated_token, user):
            raise TokenAuthenticationFailed("Token is no longer valid.", code="token_not_valid")
        return user
