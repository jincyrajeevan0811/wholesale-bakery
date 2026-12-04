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

# Vercel sets VERCEL=1 during builds and at runtime.
ON_VERCEL = bool(os.environ.get("VERCEL"))

SECRET_KEY = env("DJANGO_SECRET_KEY", "dev-insecure-key-change-me-in-production")
DEBUG = env_bool("DJANGO_DEBUG", not ON_VERCEL)
ALLOWED_HOSTS = env_list("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1")
CSRF_TRUSTED_ORIGINS = env_list("DJANGO_CSRF_TRUSTED_ORIGINS", "")

if ON_VERCEL:
    # Every *.vercel.app deployment URL plus any custom domain listed in DJANGO_ALLOWED_HOSTS.
    ALLOWED_HOSTS += [".vercel.app"]
    CSRF_TRUSTED_ORIGINS += ["https://*.vercel.app"]
    for _var in ("VERCEL_URL", "VERCEL_PROJECT_PRODUCTION_URL", "VERCEL_BRANCH_URL"):
        if os.environ.get(_var):
            ALLOWED_HOSTS.append(os.environ[_var])
    CSRF_TRUSTED_ORIGINS += [f"https://{h}" for h in ALLOWED_HOSTS if h and not h.startswith(".") and h not in ("localhost", "127.0.0.1")]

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

# ---------------------------------------------------------------------------
# Database
#   DATABASE_URL=mysql://USER:PASSWORD@HOST:PORT/DBNAME   (MySQL / TiDB Cloud)
#   DATABASE_URL=postgres://USER:PASSWORD@HOST:PORT/DBNAME
#   (unset)                                               -> local SQLite
# ---------------------------------------------------------------------------
from urllib.parse import parse_qs, unquote, urlparse  # noqa: E402


def database_from_url(url):
    parsed = urlparse(url)
    scheme = parsed.scheme.split("+", 1)[0].lower()
    query = {k: v[-1] for k, v in parse_qs(parsed.query).items()}
    name = unquote(parsed.path.lstrip("/"))

    if scheme == "sqlite":
        return {"ENGINE": "django.db.backends.sqlite3", "NAME": name or BASE_DIR / "db.sqlite3"}

    config = {
        "NAME": name,
        "USER": unquote(parsed.username or ""),
        "PASSWORD": unquote(parsed.password or ""),
        "HOST": parsed.hostname or "",
        "PORT": str(parsed.port or ""),
        "CONN_MAX_AGE": int(env("DB_CONN_MAX_AGE", "0" if ON_VERCEL else "60")),
    }

    if scheme in ("postgres", "postgresql", "pgsql"):
        config["ENGINE"] = "django.db.backends.postgresql"
        if query.get("sslmode"):
            config["OPTIONS"] = {"sslmode": query["sslmode"]}
        return config

    if scheme in ("mysql", "tidb", "mariadb"):
        # PyMySQL is pure Python, so it installs on Vercel without compiling mysqlclient.
        import pymysql

        pymysql.version_info = (2, 2, 1, "final", 0)  # satisfy Django's mysqlclient version check
        pymysql.install_as_MySQLdb()

        is_tidb = scheme == "tidb" or "tidbcloud.com" in config["HOST"] or env_bool("DB_IS_TIDB", False)
        config["ENGINE"] = "django_tidb" if is_tidb else "django.db.backends.mysql"
        options = {"charset": "utf8mb4", "init_command": "SET sql_mode='STRICT_TRANS_TABLES'"}
        use_ssl = query.get("ssl", query.get("ssl_mode", "true" if is_tidb else "false")).lower()
        if use_ssl not in ("false", "0", "disabled", "off"):
            import certifi

            options["ssl"] = {"ca": env("DB_SSL_CA", certifi.where())}
        config["OPTIONS"] = options
        return config

    raise ValueError(f"Unsupported DATABASE_URL scheme: {parsed.scheme}")


if env("DATABASE_URL"):
    DATABASES = {"default": database_from_url(env("DATABASE_URL"))}
elif env("POSTGRES_DB"):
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
    if ON_VERCEL:
        # Vercel's filesystem is temporary, so SQLite data would vanish. Keep the
        # build working (collectstatic) but warn loudly in the logs.
        import warnings

        warnings.warn("DATABASE_URL is not set – add your MySQL/TiDB URL in Vercel → Settings → Environment Variables.")
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": "/tmp/db.sqlite3" if ON_VERCEL else BASE_DIR / "db.sqlite3",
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

# "database" keeps uploads in the DB (needed on Vercel, which has no persistent disk).
MEDIA_STORAGE = env("MEDIA_STORAGE", "database" if ON_VERCEL else "filesystem")
STORAGES = {
    "default": {
        "BACKEND": "core.storage.DatabaseStorage" if MEDIA_STORAGE == "database"
        else "django.core.files.storage.FileSystemStorage",
    },
    "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
}

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

LOGIN_URL = "accounts:login"
LOGIN_REDIRECT_URL = "core:home"
LOGOUT_REDIRECT_URL = "accounts:login"

from django.contrib.messages import constants as message_constants  # noqa: E402

MESSAGE_TAGS = {message_constants.ERROR: "danger"}

# Vercel limits request bodies to 4.5 MB; photos are shrunk in the browser before upload.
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
    "PROOF_MAX_UPLOAD_MB": int(env("BAKERY_PROOF_MAX_UPLOAD_MB", "4" if ON_VERCEL else "5")),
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
