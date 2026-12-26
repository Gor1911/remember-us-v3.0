"""Admin configuration for users."""
from __future__ import annotations

from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin
from django.http import HttpRequest

from .models import User


@admin.register(User)
class UserAdmin(BaseUserAdmin):
    """Admin panel for User model."""

    list_display = ["email", "display_name", "role", "is_active", "created_at"]
    list_filter = ["role", "is_active", "is_staff"]
    search_fields = ["email", "display_name"]
    ordering = ["-created_at"]

    fieldsets = (
        (None, {"fields": ("email", "password")}),
        ("Profile", {"fields": ("display_name", "role", "digital_heir")}),
        ("Permissions", {"fields": ("is_active", "is_staff", "is_superuser")}),
        ("Dates", {"fields": ("created_at", "updated_at", "last_login")}),
    )
    readonly_fields = ["created_at", "updated_at", "last_login"]

    # What a non-superuser with access to users must not change, or they could promote themselves.
    SUPERUSER_ONLY = ("role", "is_staff", "is_superuser")

    def get_readonly_fields(self, request: HttpRequest, obj: User | None = None) -> list[str]:
        """Roles and permission flags are for superusers."""
        extra = () if request.user.is_superuser else self.SUPERUSER_ONLY
        return [*super().get_readonly_fields(request, obj), *extra]

    def _protected(self, request: HttpRequest, obj: User | None) -> bool:
        """Accounts with admin access can be changed only by a superuser (password included)."""
        if obj is None or request.user.is_superuser:
            return False
        return obj.is_superuser or obj.is_staff or obj.is_admin

    def has_change_permission(self, request: HttpRequest, obj: User | None = None) -> bool:
        """See _protected."""
        return super().has_change_permission(request, obj) and not self._protected(request, obj)

    def has_delete_permission(self, request: HttpRequest, obj: User | None = None) -> bool:
        """See _protected."""
        return super().has_delete_permission(request, obj) and not self._protected(request, obj)

    add_fieldsets = (
        (
            None,
            {
                "classes": ("wide",),
                "fields": ("email", "password1", "password2", "role"),
            },
        ),
    )
