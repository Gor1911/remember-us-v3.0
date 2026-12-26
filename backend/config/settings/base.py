"""Base settings shared across all environments."""
from __future__ import annotations

from pathlib import Path

import environ

BASE_DIR = Path(__file__).resolve().parent.parent.parent

env = environ.Env()
environ.Env.read_env(BASE_DIR / ".env")

# --- Core ---
SECRET_KEY = env("SECRET_KEY")
DEBUG = env.bool("DEBUG", default=False)
ALLOWED_HOSTS = env.list("ALLOWED_HOSTS", default=["localhost", "127.0.0.1"])

# --- Apps ---
DJANGO_APPS = [
    "apps.core.admin_config.SecureAdminConfig",  # django.contrib.admin with a second factor
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
]

THIRD_PARTY_APPS = [
    "rest_framework",
    "rest_framework_simplejwt",
    "rest_framework_simplejwt.token_blacklist",
    "corsheaders",
    "axes",
    "django_otp",
    "django_otp.plugins.otp_totp",
    "django_filters",
    "storages",
]

LOCAL_APPS = [
    "apps.core",
    "apps.users",
    "apps.pages",
    "apps.media",
    "apps.qr",
    "apps.audit",
    "apps.payments",
    "apps.reports",
    "apps.consent",
    "apps.notifications",
    "apps.api",
]

INSTALLED_APPS = DJANGO_APPS + THIRD_PARTY_APPS + LOCAL_APPS

# --- Middleware ---
MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "corsheaders.middleware.CorsMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django_otp.middleware.OTPMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "apps.api.middleware.NoIndexMiddleware",
    "axes.middleware.AxesMiddleware",  # must stay last
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.debug",
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"

# --- Database ---
DATABASES = {
    "default": env.db("DATABASE_URL", default="sqlite:///db.sqlite3"),
}
DATABASES["default"]["CONN_MAX_AGE"] = 60

# --- Custom Auth ---
AUTH_USER_MODEL = "users.User"
AUTHENTICATION_BACKENDS = [
    "axes.backends.AxesStandaloneBackend",  # refuses locked-out sign-ins before the password check
    "django.contrib.auth.backends.ModelBackend",
]

# --- Second factor for administrators (manage.py enroll_admin_totp <email>) ---
ADMIN_OTP_REQUIRED = env.bool("ADMIN_OTP_REQUIRED", default=True)
OTP_TOTP_ISSUER = "Empire of Legacy"
OTP_ADMIN_HIDE_SENSITIVE_DATA = True

# --- Failed sign-ins: one address trying one account is locked out for a while ---
AXES_FAILURE_LIMIT = 10
AXES_COOLOFF_TIME = 0.25  # hours
AXES_LOCKOUT_PARAMETERS = [["username", "ip_address"]]
AXES_RESET_ON_SUCCESS = True
AXES_ENABLE_ACCESS_FAILURE_LOG = True
AXES_CLIENT_IP_CALLABLE = "apps.core.net.client_ip"
AXES_USERNAME_CALLABLE = "apps.users.login_guard.login_name"
AXES_VERBOSE = False

# --- Password Validation ---
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

# --- Internationalization ---
LANGUAGE_CODE = "en-us"
TIME_ZONE = "UTC"
USE_I18N = False
USE_TZ = True

# --- Static & Media ---
STATIC_URL = "/static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
MEDIA_URL = "/media/"
MEDIA_ROOT = BASE_DIR / "mediafiles"
# Private media is served only via signed, expiring URLs (/media/s/<token>/<name>).
MEDIA_URL_MAX_AGE = env.int("MEDIA_URL_MAX_AGE", default=6 * 3600)  # seconds
# True behind nginx: Django authorizes, nginx streams from the internal /protected-media/.
MEDIA_USE_X_ACCEL = env.bool("MEDIA_USE_X_ACCEL", default=False)

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# --- Proxy trust (only enable when behind a proxy that sets X-Forwarded-For) ---
TRUST_X_FORWARDED_FOR = env.bool("TRUST_X_FORWARDED_FOR", default=False)

# --- REST Framework ---
REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "apps.api.auth.VersionedJWTAuthentication",
    ],
    "DEFAULT_PERMISSION_CLASSES": [
        "rest_framework.permissions.IsAuthenticated",
    ],
    # JSON only: no HTML API browser
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
    "DEFAULT_FILTER_BACKENDS": [
        "django_filters.rest_framework.DjangoFilterBackend",
        "rest_framework.filters.OrderingFilter",
    ],
    "DEFAULT_PAGINATION_CLASS": "apps.api.pagination.StandardPagination",
    "PAGE_SIZE": 20,
    "EXCEPTION_HANDLER": "apps.api.exceptions.custom_exception_handler",
    "DEFAULT_THROTTLE_CLASSES": [
        "rest_framework.throttling.AnonRateThrottle",
        "rest_framework.throttling.UserRateThrottle",
        "rest_framework.throttling.ScopedRateThrottle",
        "apps.api.throttling.WriteRateThrottle",
    ],
    "DEFAULT_THROTTLE_RATES": {
        "anon": "300/min",
        "user": "1000/min",
        "scan": "30/min",
        "write": "60/min",
        "auth": "10/min",
        "register": "10/hour",
        "refresh": "60/min",
        "report": "5/hour",
        "consent": "30/hour",
    },
    # `?format=` is used by the QR download endpoint (png|svg), not for renderer selection.
    "URL_FORMAT_OVERRIDE": None,
    # 1 proxy (nginx) when X-Forwarded-For is trusted, otherwise use REMOTE_ADDR.
    "NUM_PROXIES": 1 if TRUST_X_FORWARDED_FOR else 0,
}

# --- Media upload limits ---
MAX_IMAGE_UPLOAD_BYTES = 15 * 1024 * 1024
MAX_IMAGE_PIXELS = 60_000_000  # width x height; a decoded photo must fit in memory
MAX_VIDEO_UPLOAD_BYTES = 200 * 1024 * 1024
MAX_LIVING_PORTRAIT_BYTES = 100 * 1024 * 1024
# An animated GIF is accepted as a Living Portrait and converted to MP4 with ffmpeg.
MAX_LIVING_PORTRAIT_GIF_BYTES = 30 * 1024 * 1024
FFMPEG_BINARY = env("FFMPEG_BINARY", default="ffmpeg")
GIF_TRANSCODE_TIMEOUT_SECONDS = 60
MAX_GALLERY_PHOTOS = 10  # per page; the primary portrait is not counted
MIN_BIOGRAPHY_LENGTH = 20  # characters, after trimming whitespace
MAX_BIOGRAPHY_LENGTH = 20_000  # same as the form's textarea

# --- Per-account limits ---
MAX_UNPAID_DRAFTS = 5
MAX_NEW_PAGES_PER_DAY = 20  # deleted ones included
STORAGE_QUOTA_BYTES = 300 * 1024 * 1024
STORAGE_QUOTA_PER_PAID_PAGE_BYTES = 1024 * 1024 * 1024
MIN_FREE_DISK_BYTES = 2 * 1024 * 1024 * 1024  # uploads stop below this; the database needs the rest

# How long deleted memorials and files are kept before purge_deleted erases them, and how long
# QR scans and sign-in attempts are kept
PURGE_DELETED_AFTER_DAYS = 30
LOG_RETENTION_DAYS = 90
RESET_EMAILS_PER_HOUR = 3  # per address
DATA_UPLOAD_MAX_MEMORY_SIZE = 10 * 1024 * 1024  # non-file request bodies
FILE_UPLOAD_MAX_MEMORY_SIZE = 5 * 1024 * 1024  # larger files spool to disk

# --- JWT ---
from datetime import timedelta  # noqa: E402

SIMPLE_JWT = {
    "ACCESS_TOKEN_LIFETIME": timedelta(hours=1),
    "REFRESH_TOKEN_LIFETIME": timedelta(days=30),
    "ROTATE_REFRESH_TOKENS": True,
    "BLACKLIST_AFTER_ROTATION": True,
    "AUTH_HEADER_TYPES": ("Bearer",),
    "USER_ID_FIELD": "id",
    "USER_ID_CLAIM": "user_id",
}

REFRESH_TOKEN_ROTATE_AFTER = timedelta(days=1)

# --- Legal ---
LEGAL_TERMS_VERSION = env("LEGAL_TERMS_VERSION", default="draft-2026-10")

# --- CORS ---
CORS_ALLOWED_ORIGINS = env.list(
    "CORS_ALLOWED_ORIGINS", default=["http://localhost:3000"]
)
CORS_ALLOW_CREDENTIALS = True

# --- Redis / Cache ---
REDIS_URL = env("REDIS_URL", default="redis://localhost:6379/0")

CACHES = {
    "default": {
        "BACKEND": "django_redis.cache.RedisCache",
        "LOCATION": REDIS_URL,
        "OPTIONS": {"CLIENT_CLASS": "django_redis.client.DefaultClient"},
        "TIMEOUT": 300,
    }
}

# --- Celery ---
CELERY_BROKER_URL = env("CELERY_BROKER_URL", default="redis://localhost:6379/1")
CELERY_RESULT_BACKEND = env("CELERY_RESULT_BACKEND", default="redis://localhost:6379/2")
CELERY_TASK_SERIALIZER = "json"
CELERY_RESULT_SERIALIZER = "json"
CELERY_ACCEPT_CONTENT = ["json"]
CELERY_TIMEZONE = "UTC"
# Requests queue emails: with the broker down they must give up quickly instead of hanging
CELERY_BROKER_TRANSPORT_OPTIONS = {"socket_connect_timeout": 3}
CELERY_TASK_PUBLISH_RETRY_POLICY = {"max_retries": 1, "interval_start": 0.2}

# --- AWS S3 ---
AWS_ACCESS_KEY_ID = env("AWS_ACCESS_KEY_ID", default="")
AWS_SECRET_ACCESS_KEY = env("AWS_SECRET_ACCESS_KEY", default="")
AWS_STORAGE_BUCKET_NAME = env("AWS_STORAGE_BUCKET_NAME", default="remember-us-media")
AWS_S3_REGION_NAME = env("AWS_S3_REGION_NAME", default="us-east-1")
AWS_S3_CUSTOM_DOMAIN = None  # a custom domain would disable presigned URLs
AWS_DEFAULT_ACL = "private"
AWS_QUERYSTRING_AUTH = True
AWS_QUERYSTRING_EXPIRE = MEDIA_URL_MAX_AGE
AWS_S3_FILE_OVERWRITE = False

# --- Email ---
EMAIL_BACKEND = env("EMAIL_BACKEND", default="django.core.mail.backends.smtp.EmailBackend")
EMAIL_HOST = env("EMAIL_HOST", default="localhost")
EMAIL_PORT = env.int("EMAIL_PORT", default=587)
EMAIL_HOST_USER = env("EMAIL_HOST_USER", default="")
EMAIL_HOST_PASSWORD = env("EMAIL_HOST_PASSWORD", default="")
EMAIL_USE_TLS = env.bool("EMAIL_USE_TLS", default=True)
EMAIL_TIMEOUT = env.int("EMAIL_TIMEOUT", default=20)  # seconds; a stuck server must not block the worker
DEFAULT_FROM_EMAIL = env("DEFAULT_FROM_EMAIL", default="Empire of Legacy <no-reply@example.com>")
PASSWORD_RESET_TIMEOUT = 60 * 60 * 3  # seconds

# --- External APIs ---
LIVEPORTRAIT_API_KEY = env("LIVEPORTRAIT_API_KEY", default="")
FRONTEND_URL = env("FRONTEND_URL", default="http://localhost:3000")

# --- Stripe (Checkout, one-time payments). Leave empty to disable payments. ---
STRIPE_SECRET_KEY = env("STRIPE_SECRET_KEY", default="")
STRIPE_WEBHOOK_SECRET = env("STRIPE_WEBHOOK_SECRET", default="")
STRIPE_PRICE_STANDARD = env("STRIPE_PRICE_STANDARD", default="")
STRIPE_PRICE_PREMIUM = env("STRIPE_PRICE_PREMIUM", default="")

# --- Security headers on memorial pages ---
MEMORIAL_NOINDEX = True

# --- QR hash config ---
QR_HASH_LENGTH = 12  # min 10 per rules
