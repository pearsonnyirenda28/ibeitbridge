"""
iBeitbridge — Municipal Smart Integrated Document Management System
Beitbridge Municipality

Rebranded from the generic SIDMS scaffold. Change BRAND_NAME / BRAND_SHORT_NAME
below (and static/img/logo.png) to re-skin this for another council.
"""

from pathlib import Path
import os

BASE_DIR = Path(__file__).resolve().parent.parent

# ---------------------------------------------------------------------------
# BRANDING — change these to rebrand the whole system
# ---------------------------------------------------------------------------
BRAND_NAME = "iBeitbridge — Municipal Smart Integrated Document Management System"
BRAND_SHORT_NAME = "iBeitbridge"
BRAND_COUNCIL = "Beitbridge Municipality"
BRAND_PRIMARY_COLOR = "#8FA680"   # sage green (pastel)
BRAND_ACCENT_COLOR = "#D9B26A"    # pastel gold

# ---------------------------------------------------------------------------
# SECURITY
# ---------------------------------------------------------------------------
SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY", "dev-secret-key-change-me-in-production")
DEBUG = os.environ.get("DJANGO_DEBUG", "True") == "True"
ALLOWED_HOSTS = os.environ.get("DJANGO_ALLOWED_HOSTS", "*").split(",")

# ---------------------------------------------------------------------------
# APPLICATIONS
# ---------------------------------------------------------------------------
INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django.contrib.humanize",

    # Local apps
    "core",
    "accounts",
    "departments",
    "documents",
    "ocr",
    "workflows",
    "board_meetings",
    "notifications",
    "simple_history",
    "mfa",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "core.middleware.SelectiveGZipMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "core.middleware.DatabaseSwitchMiddleware",
    "core.middleware.SlidingSessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "simple_history.middleware.HistoryRequestMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "ibeitbridge.urls"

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
                "core.context_processors.branding",
                "notifications.context_processors.unread_count",
            ],
        },
    },
]

WSGI_APPLICATION = "ibeitbridge.wsgi.application"

# ---------------------------------------------------------------------------
# DATABASE — PostgreSQL recommended for production (full-text search on OCR
# text, JSONField support). Defaults to SQLite so the project runs instantly
# out of the box for evaluation / demo purposes.
# ---------------------------------------------------------------------------
DATABASES = {
    "default": {
        "ENGINE": os.environ.get("DB_ENGINE", "django.db.backends.sqlite3"),
        "NAME": os.environ.get("DB_NAME", BASE_DIR / "db.sqlite3"),
        "USER": os.environ.get("DB_USER", ""),
        "PASSWORD": os.environ.get("DB_PASSWORD", ""),
        "HOST": os.environ.get("DB_HOST", ""),
        "PORT": os.environ.get("DB_PORT", ""),
        # 0 = close the connection after every request (Django's default,
        # and the right choice for SQLite / `runserver`). On PostgreSQL in
        # production set DB_CONN_MAX_AGE=60 to reuse connections and skip
        # the per-request connect cost.
        "CONN_MAX_AGE": int(os.environ.get("DB_CONN_MAX_AGE", "0")),
    },
    "archive": {
        "ENGINE": os.environ.get("ARCHIVE_DB_ENGINE", "django.db.backends.sqlite3"),
        "NAME": os.environ.get("ARCHIVE_DB_NAME", BASE_DIR / "archive.sqlite3"),
        "USER": os.environ.get("ARCHIVE_DB_USER", ""),
        "PASSWORD": os.environ.get("ARCHIVE_DB_PASSWORD", ""),
        "HOST": os.environ.get("ARCHIVE_DB_HOST", ""),
        "PORT": os.environ.get("ARCHIVE_DB_PORT", ""),
    },
}

DATABASE_CHOICES = [
    ("default", "Production"),
    ("archive", "Archive / Training"),
]
DATABASE_ROUTERS = ["core.db_router.SessionDatabaseRouter"]

AUTH_USER_MODEL = "accounts.User"

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator", "OPTIONS": {"min_length": 8}},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

# ---------------------------------------------------------------------------
# WebAuthn (biometric / security-key MFA)
#
# WebAuthn only works over `localhost` or genuine HTTPS -- a browser
# security requirement, not something this code can work around. The
# defaults below are for local development only. Once deployed, set
# WEBAUTHN_RP_ID to the real domain (e.g. "ibeitbridge.example.org", no
# scheme, no port) and WEBAUTHN_ORIGIN to the real https:// URL -- if
# these don't exactly match what the browser sees, every registration
# and authentication attempt fails.
# ---------------------------------------------------------------------------
# Leave BOTH of these unset in development: with DEBUG on, the site address
# is detected from the request, so any port works (http://localhost:8001 etc).
# They MUST be set explicitly in production (and never auto-detected from a
# Host header there). Note 127.0.0.1 / LAN IPs can never work -- browsers
# only allow WebAuthn on `localhost` or real HTTPS domains.
WEBAUTHN_RP_ID = os.environ.get("WEBAUTHN_RP_ID", "")
WEBAUTHN_RP_NAME = os.environ.get("WEBAUTHN_RP_NAME", BRAND_SHORT_NAME)
WEBAUTHN_ORIGIN = os.environ.get("WEBAUTHN_ORIGIN", "")

# Needed when the site is reached through an HTTPS front door that terminates TLS
# in front of Django (a tunnel, Caddy, nginx): Django then sees plain HTTP and would
# reject POSTs as cross-origin. Comma-separated, scheme included, e.g.
#   CSRF_TRUSTED_ORIGINS=https://ibeitbridge.example.org
CSRF_TRUSTED_ORIGINS = [o.strip() for o in os.environ.get("CSRF_TRUSTED_ORIGINS", "").split(",") if o.strip()]

# ---------------------------------------------------------------------------
# MFA policy -- who is expected to enroll a security device.
#
# Deliberately a SOFT policy (a persistent reminder banner + visibility
# in Manage Users for admins to follow up), not a hard technical block
# on login. A hard block risks locking someone out entirely if their
# authenticator becomes unavailable, with no recovery path built here --
# that's a real risk for a small council IT team to take on without a
# tested account-recovery process in place first.
# ---------------------------------------------------------------------------
MFA_REQUIRED_FOR_STAFF = os.environ.get("MFA_REQUIRED_FOR_STAFF", "True") == "True"

LANGUAGE_CODE = "en-us"
TIME_ZONE = "Africa/Harare"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATICFILES_DIRS = [BASE_DIR / "static"]
STATIC_ROOT = BASE_DIR / "staticfiles"

MEDIA_URL = "media/"
MEDIA_ROOT = BASE_DIR / "media"

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

LOGIN_URL = "accounts:login"
LOGIN_REDIRECT_URL = "core:dashboard"
LOGOUT_REDIRECT_URL = "accounts:login"

# ---------------------------------------------------------------------------
# Session timeout
#
# SESSION_TIMEOUT_SECONDS is used two ways:
#   1. Server-side: SESSION_COOKIE_AGE — Django expires the session cookie
#      after this many seconds regardless of anything else. This is the
#      backstop that still works even with JavaScript disabled.
#   2. Client-side: exposed via core/context_processors.py to drive the
#      real inactivity detector in base.html, which watches for genuine
#      user interaction (mouse/keyboard/touch) — NOT just "did any HTTP
#      request happen." That distinction matters here specifically
#      because the notification bell polls the server every 20 seconds
#      in the background; if session refresh were tied to any request,
#      a forgotten-but-open tab would never time out. The client-side
#      timer is what actually enforces "logged out after N minutes of
#      no one touching the keyboard/mouse."
#
# SESSION_SAVE_EVERY_REQUEST is deliberately True so that genuine activity
# (actual page navigation, not background polling) does correctly extend
# the server-side session too — the two layers work together, not against
# each other.
# ---------------------------------------------------------------------------
SESSION_TIMEOUT_SECONDS = int(os.environ.get("SESSION_TIMEOUT_SECONDS", 1800))  # 30 minutes
SESSION_COOKIE_AGE = SESSION_TIMEOUT_SECONDS
# Was True -- which wrote the session to the database on EVERY request,
# including the notification bell's background poll (every 20s per open
# tab) and, worse, meant that polling silently kept the server-side
# session alive forever, defeating the idle timeout it was meant to back
# up. core.middleware.SlidingSessionMiddleware now extends the session
# only on real (non-polling) requests, so activity still slides the
# expiry but background polling neither writes nor extends anything.
SESSION_SAVE_EVERY_REQUEST = False
SESSION_EXPIRE_AT_BROWSER_CLOSE = False

# ---------------------------------------------------------------------------
# ASYNC / CELERY (OCR processing + notifications) — uncomment when Redis is
# available. See README for setup instructions.
# ---------------------------------------------------------------------------
# CELERY_BROKER_URL = os.environ.get("CELERY_BROKER_URL", "redis://localhost:6379/0")
# CELERY_RESULT_BACKEND = CELERY_BROKER_URL

# ---------------------------------------------------------------------------
# AI / OCR — Google AI Studio (Gemini API)
# Get a key at https://aistudio.google.com/app/apikey and set it as an
# environment variable. Never commit a real key to source control — this
# reads from the environment / .env only.
# ---------------------------------------------------------------------------
GOOGLE_AI_API_KEY = os.environ.get("GOOGLE_AI_API_KEY", "")
# Model naming has moved fast: gemini-2.0-flash was deprecated and shut
# down June 1, 2026. Current docs (as of mid-2026) show gemini-3.5-flash
# as the standard example model for the Interactions API. Check
# https://ai.google.dev/gemini-api/docs/models if this ever needs updating
# again — Google has changed this more than once.
GOOGLE_AI_MODEL = os.environ.get("GOOGLE_AI_MODEL", "gemini-3.5-flash")
# Run AI/OCR in a background thread so uploads return immediately instead
# of blocking on the Gemini round-trip. Set OCR_ASYNC=False to fall back
# to the old synchronous behaviour. (Threads are a stop-gap, not a
# substitute for Celery -- a restart mid-OCR loses that job.)
OCR_ASYNC = os.environ.get("OCR_ASYNC", "True") == "True"

# File compression on upload (see documents/compression.py for the reasoning).
# Images: downscaled to COMPRESS_IMAGE_MAX_DIM px on the long side and
# re-encoded in the same format. PDFs are OFF by default because rewriting a
# PDF -- even losslessly -- breaks any digital signature.
COMPRESS_UPLOADS = os.environ.get("COMPRESS_UPLOADS", "True") == "True"
COMPRESS_IMAGE_MAX_DIM = int(os.environ.get("COMPRESS_IMAGE_MAX_DIM", "2600"))
COMPRESS_JPEG_QUALITY = int(os.environ.get("COMPRESS_JPEG_QUALITY", "85"))
COMPRESS_PDFS = os.environ.get("COMPRESS_PDFS", "False") == "True"

# ---------------------------------------------------------------------------
# Video conferencing — Jitsi Meet
# meet.jit.si (the default here) is Jitsi's free public server. Per Jitsi's
# own documentation, it is explicitly for testing/prototyping and "not
# meant for use in production applications" — no uptime guarantee, shared
# capacity, no SLA. For real municipal use, either self-host Jitsi (free,
# open-source, runs via Docker) or use Jitsi as a Service (JaaS, 8x8.vc),
# then just change this one setting — nothing else in the code changes.
# ---------------------------------------------------------------------------
JITSI_DOMAIN = os.environ.get("JITSI_DOMAIN", "meet.jit.si")
