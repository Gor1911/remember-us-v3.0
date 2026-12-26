"""Django admin with a second factor (authenticator app)."""
from __future__ import annotations

from django.conf import settings
from django.contrib.admin.forms import AdminAuthenticationForm
from django.contrib.admin.sites import AdminSite
from django.http import HttpRequest
from django_otp.admin import OTPAdminAuthenticationForm, OTPAdminSite


class SecureAdminSite(OTPAdminSite):
    """Asks for a code when ADMIN_OTP_REQUIRED is on (off only in local development)."""

    def __init__(self, name: str = "admin") -> None:
        super().__init__(name)

    @property
    def login_form(self) -> type[AdminAuthenticationForm]:
        """Password and code, or the plain password form."""
        return (
            OTPAdminAuthenticationForm if settings.ADMIN_OTP_REQUIRED else AdminAuthenticationForm
        )

    @property
    def login_template(self) -> str | None:
        """Template that matches the form."""
        return OTPAdminSite.login_template if settings.ADMIN_OTP_REQUIRED else None

    def has_permission(self, request: HttpRequest) -> bool:
        """Staff only, and with a verified code when it is required."""
        if settings.ADMIN_OTP_REQUIRED:
            return super().has_permission(request)
        return AdminSite.has_permission(self, request)
