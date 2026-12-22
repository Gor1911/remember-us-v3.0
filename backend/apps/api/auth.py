"""JWT with revocation: a per-user token version, plus the simplejwt blacklist for logout.

Every token carries ``tv`` (the user's ``token_version`` when it was issued). Raising the
version (password reset, account deletion) invalidates all access and refresh tokens of
that user at once, including rotated refresh tokens the blacklist never saw.
Tokens issued before this claim existed count as version 0.
"""
from __future__ import annotations

from typing import Any

from django.contrib.auth import get_user_model
from rest_framework_simplejwt.authentication import JWTAuthentication
from rest_framework_simplejwt.exceptions import AuthenticationFailed, InvalidToken
from rest_framework_simplejwt.serializers import (
    TokenObtainPairSerializer,
    TokenRefreshSerializer,
)
from rest_framework_simplejwt.settings import api_settings
from rest_framework_simplejwt.tokens import RefreshToken, Token

TOKEN_VERSION_CLAIM = "tv"


def token_is_current(token: Token, user: Any) -> bool:
    """True when the token was issued at the user's current token version."""
    return int(token.get(TOKEN_VERSION_CLAIM, 0)) == user.token_version


class VersionedTokenObtainPairSerializer(TokenObtainPairSerializer):
    """Login: stamps the user's token version into the refresh (and its access) token."""

    @classmethod
    def get_token(cls, user: Any) -> Token:
        """Issue a refresh token carrying the token version."""
        token = super().get_token(user)
        token[TOKEN_VERSION_CLAIM] = user.token_version
        return token


class VersionedTokenRefreshSerializer(TokenRefreshSerializer):
    """Refresh: refuses tokens of deleted/deactivated users and of an old token version."""

    def validate(self, attrs: dict[str, Any]) -> dict[str, str]:
        """Check the owner of the refresh token before rotating it."""
        refresh = RefreshToken(attrs["refresh"])  # signature, expiry, blacklist
        user_id = refresh.get(api_settings.USER_ID_CLAIM)
        user = (
            get_user_model()
            .objects.filter(**{api_settings.USER_ID_FIELD: user_id})
            .only("id", "is_active", "is_deleted", "token_version")
            .first()
        )
        if user is None or not user.is_active or user.is_deleted or not token_is_current(refresh, user):
            raise InvalidToken("Token is no longer valid.")
        return super().validate(attrs)


class VersionedJWTAuthentication(JWTAuthentication):
    """Bearer auth that also rejects access tokens of an old token version."""

    def get_user(self, validated_token: Token) -> Any:
        """Resolve the user, then compare token versions."""
        user = super().get_user(validated_token)
        if not token_is_current(validated_token, user):
            raise AuthenticationFailed("Token is no longer valid.", code="token_not_valid")
        return user
