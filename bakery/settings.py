"""
Django settings for the Wholesale Bakery management system.

Values that change between environments are read from environment
variables (see `.env.example`). Sensible development defaults are provided
so `python manage.py runserver` works out of the box.
"""
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent


def env(name, default=None):
    return os.environ.get(name, default)


def env_bool(name, default=False):
    value = os.environ.get(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def env_list(name, default=""):
    return [item.strip() for item in os.environ.get(name, default).split(",") if item.strip()]


# Load a local .env file if present (simple KEY=VALUE parser, no extra dependency).
_env_file = BASE_DIR / ".env"
if _env_file.exists():
    for _line in _env_file.read_text(encoding="utf-8").splitlines():
        _line = _line.strip()
        if not _line or _line.startswith("#") or "=" not in _line:
            continue
        _key, _value = _line.split("=", 1)
        os.environ.setdefault(_key.strip(), _value.strip().strip('"').strip("'"))

SECRET_KEY = env("DJANGO_SECRET_KEY", "dev-insecure-key-change-me-in-production")
DEBUG = env_bool("DJANGO_DEBUG", True)
ALLOWED_HOSTS = env_list("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1")
CSRF_TRUSTED_ORIGINS = env_list("DJANGO_CSRF_TRUSTED_ORIGINS", "")

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django.contrib.humanize",
    # Project apps
    "accounts.apps.AccountsConfig",
    "core.apps.CoreConfig",
    "catalog.apps.CatalogConfig",
    "production.apps.ProductionConfig",
    "delivery.apps.DeliveryConfig",
    "stock.apps.StockConfig",
    "billing.apps.BillingConfig",
    "finance.apps.FinanceConfig",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "bakery.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "core.context_processors.app_context",
            ],
            "builtins": ["core.templatetags.bakery_tags"],
        },
    },
]

WSGI_APPLICATION = "bakery.wsgi.application"

# Database: SQLite by default, PostgreSQL when POSTGRES_DB is set.
if env("POSTGRES_DB"):
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.postgresql",
            "NAME": env("POSTGRES_DB"),
            "USER": env("POSTGRES_USER", "postgres"),
            "PASSWORD": env("POSTGRES_PASSWORD", ""),
            "HOST": env("POSTGRES_HOST", "localhost"),
            "PORT": env("POSTGRES_PORT", "5432"),
            "CONN_MAX_AGE": 60,
        }
    }
else:
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": BASE_DIR / "db.sqlite3",
        }
    }

AUTH_USER_MODEL = "accounts.User"

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator", "OPTIONS": {"min_length": 6}},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
]

LANGUAGE_CODE = "en-in"
TIME_ZONE = env("DJANGO_TIME_ZONE", "Asia/Kolkata")
USE_I18N = True
USE_TZ = True

STATIC_URL = "/static/"
STATICFILES_DIRS = [BASE_DIR / "static"]
STATIC_ROOT = BASE_DIR / "staticfiles"

# Uploaded proofs are NOT served publicly; they are streamed through a
# login-protected view (see production.views.proof_file).
MEDIA_URL = "/media/"
MEDIA_ROOT = Path(env("DJANGO_MEDIA_ROOT", str(BASE_DIR / "media")))

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

LOGIN_URL = "accounts:login"
LOGIN_REDIRECT_URL = "core:home"
LOGOUT_REDIRECT_URL = "accounts:login"

from django.contrib.messages import constants as message_constants  # noqa: E402

MESSAGE_TAGS = {message_constants.ERROR: "danger"}

FILE_UPLOAD_MAX_MEMORY_SIZE = 5 * 1024 * 1024
DATA_UPLOAD_MAX_MEMORY_SIZE = 10 * 1024 * 1024

if not DEBUG:
    SESSION_COOKIE_SECURE = env_bool("DJANGO_SECURE_COOKIES", True)
    CSRF_COOKIE_SECURE = env_bool("DJANGO_SECURE_COOKIES", True)
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    SECURE_CONTENT_TYPE_NOSNIFF = True

# ---------------------------------------------------------------------------
# Business settings
# ---------------------------------------------------------------------------
BAKERY = {
    "COMPANY_NAME": env("BAKERY_COMPANY_NAME", "Faez Rumali"),
    "COMPANY_TAGLINE": env("BAKERY_COMPANY_TAGLINE", "Wholesale Rumali Roti & Kuboos"),
    "COMPANY_PHONE": env("BAKERY_COMPANY_PHONE", ""),
    "CURRENCY_SYMBOL": "₹",
    "BILL_PREFIX": env("BAKERY_BILL_PREFIX", "FR"),
    "PROOF_MAX_UPLOAD_MB": int(env("BAKERY_PROOF_MAX_UPLOAD_MB", "5")),
    # How bills are dispatched by `manage.py send_daily_bills`:
    #   console        -> only logged (safe default for development)
    #   webhook        -> POST JSON to BILL_WEBHOOK_URL (any WhatsApp/SMS gateway)
    #   whatsapp_cloud -> Meta WhatsApp Cloud API (phone numbers only)
    "BILL_DISPATCH_BACKEND": env("BILL_DISPATCH_BACKEND", "console"),
    "BILL_WEBHOOK_URL": env("BILL_WEBHOOK_URL", ""),
    "BILL_WEBHOOK_TOKEN": env("BILL_WEBHOOK_TOKEN", ""),
    "WHATSAPP_CLOUD_TOKEN": env("WHATSAPP_CLOUD_TOKEN", ""),
    "WHATSAPP_CLOUD_PHONE_NUMBER_ID": env("WHATSAPP_CLOUD_PHONE_NUMBER_ID", ""),
    "WHATSAPP_CLOUD_API_VERSION": env("WHATSAPP_CLOUD_API_VERSION", "v21.0"),
    "DEFAULT_COUNTRY_CODE": env("BAKERY_DEFAULT_COUNTRY_CODE", "91"),
}

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {"simple": {"format": "[{asctime}] {levelname} {name}: {message}", "style": "{"}},
    "handlers": {"console": {"class": "logging.StreamHandler", "formatter": "simple"}},
    "loggers": {
        "billing": {"handlers": ["console"], "level": "INFO", "propagate": False},
        "django": {"handlers": ["console"], "level": "WARNING"},
    },
}
