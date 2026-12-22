"""Public endpoint that records a cookie-consent choice."""
from __future__ import annotations

from rest_framework import serializers, status
from rest_framework.decorators import (
    api_view,
    authentication_classes,
    permission_classes,
    throttle_classes,
)
from rest_framework.permissions import AllowAny
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.throttling import SimpleRateThrottle

from apps.api.views import success

from .models import ConsentAction, ConsentRecord

#: Keep in sync with CATEGORIES in frontend/components/consent/consentModel.ts.
CATEGORIES = ("necessary", "functional", "analytics", "marketing")


class ConsentSerializer(serializers.Serializer):
    """Body sent by the consent banner / settings dialog."""

    consent_id = serializers.UUIDField()
    policy_version = serializers.CharField(max_length=32)
    action = serializers.ChoiceField(choices=ConsentAction.choices)
    categories = serializers.DictField(child=serializers.BooleanField(), allow_empty=False)

    def validate_categories(self, value: dict[str, bool]) -> dict[str, bool]:
        """Only known categories; every one present in the stored record; necessary always on."""
        unknown = set(value) - set(CATEGORIES)
        if unknown:
            raise serializers.ValidationError(f"Unknown categories: {', '.join(sorted(unknown))}.")
        return {c: c == "necessary" or value.get(c) is True for c in CATEGORIES}


class ConsentThrottle(SimpleRateThrottle):
    """`consent` rate per client IP. The IP lives only in the throttle cache, never in the record."""

    scope = "consent"

    def get_cache_key(self, request: Request, view: object) -> str | None:
        """Key the counter by client address, like AnonRateThrottle."""
        return self.cache_format % {"scope": self.scope, "ident": self.get_ident(request)}


@api_view(["POST"])
@authentication_classes([])
@permission_classes([AllowAny])
@throttle_classes([ConsentThrottle])
def consent_create(request: Request) -> Response:
    """Store one anonymous consent record. No authentication, cookies or IP address involved."""
    serializer = ConsentSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    ConsentRecord.objects.create(
        **serializer.validated_data,
        user_agent=request.META.get("HTTP_USER_AGENT", "")[:256],
    )
    return success(status_code=status.HTTP_201_CREATED)
