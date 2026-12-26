"""App config that makes SecureAdminSite the default admin site."""
from __future__ import annotations

from django.contrib.admin.apps import AdminConfig


class SecureAdminConfig(AdminConfig):
    default_site = "apps.core.admin_site.SecureAdminSite"
