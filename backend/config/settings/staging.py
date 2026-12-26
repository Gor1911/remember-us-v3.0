"""Staging / demo settings — production-like but without S3 and with HTTP."""
from __future__ import annotations

from .prod import *  # noqa: F401, F403

# Local file storage instead of S3
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
}

# HTTPS is terminated by nginx. HTTPS_ENABLED=true in .env.prod once the site has a certificate:
# cookies become Secure. nginx (not Django) redirects http -> https and sends HSTS for every
# response, pages included, so Django adds neither.
HTTPS_ENABLED = env.bool("HTTPS_ENABLED", default=False)  # noqa: F405
SECURE_SSL_REDIRECT = False
SESSION_COOKIE_SECURE = HTTPS_ENABLED
CSRF_COOKIE_SECURE = HTTPS_ENABLED
SECURE_HSTS_SECONDS = 0
SECURE_HSTS_INCLUDE_SUBDOMAINS = False
SECURE_HSTS_PRELOAD = False
