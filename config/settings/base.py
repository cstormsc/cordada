from pathlib import Path

import environ
from django.core.exceptions import ImproperlyConfigured

BASE_DIR = Path(__file__).resolve().parents[2]

env = environ.Env()

SECRET_KEY = env("DJANGO_SECRET_KEY")
DEBUG = env.bool("DJANGO_DEBUG", default=False)
ALLOWED_HOSTS = env.list("DJANGO_ALLOWED_HOSTS", default=[])
# Sites that may post forms over HTTPS, e.g. "https://*.trycloudflare.com" for a tunnel.
CSRF_TRUSTED_ORIGINS = env.list("DJANGO_CSRF_TRUSTED_ORIGINS", default=[])
# Behind a tunnel or proxy that terminates HTTPS, trust its X-Forwarded-Proto header so
# links built for emails (invitations) start with https://. Only set it behind one.
# The same switch makes the login throttle count failures per visitor, not per proxy.
BEHIND_HTTPS_PROXY = env.bool("DJANGO_BEHIND_HTTPS_PROXY", default=False)
if BEHIND_HTTPS_PROXY:
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")

# The example key is public (it is in the repository) and signs the personal links of
# questionnaires and courses: fine on this machine alone, never where others can reach it.
EXAMPLE_SECRET_KEY = "change-me-local-only"
if SECRET_KEY == EXAMPLE_SECRET_KEY and (BEHIND_HTTPS_PROXY or not DEBUG):
    raise ImproperlyConfigured(
        "DJANGO_SECRET_KEY is still the example value. Set a random one in .env "
        "(for example the output of `openssl rand -hex 32`) before sharing the site."
    )

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django.contrib.postgres",
    "django_htmx",
    "simple_history",
    "apps.core",
    "apps.catalogs",
    "apps.matriz",
    "apps.ruta",
    "apps.bitacora",
    "apps.formularios",
    "apps.aprendizaje",
    "apps.dashboard",
    "apps.guia",
    "apps.asistente",
    "apps.plataforma",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",  # CSS and JS, also with DEBUG off
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.locale.LocaleMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "django_htmx.middleware.HtmxMiddleware",
    "apps.core.middleware.ClientMiddleware",
    "simple_history.middleware.HistoryRequestMiddleware",
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"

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
                "apps.core.navigation.nav",
            ],
        },
    },
]

FORM_RENDERER = "apps.guia.renderer.FormRenderer"

DATABASES = {"default": env.db("DATABASE_URL")}

# Shared by all server processes (login throttling). Created by `createcachetable`.
CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.db.DatabaseCache",
        "LOCATION": "cordada_cache",
    }
}

# Parte B §13, decided October 2026.
FORMULARIOS_ENLACE_DIAS = env.int("FORMULARIOS_ENLACE_DIAS", default=60)  # from export
DATA_RETENTION_YEARS = env.int("DATA_RETENTION_YEARS", default=5)  # per-client override
# Field-guide assistant, answered by a local model through Ollama (no per-question charges).
# Empty URL turns it off. From Docker on a Mac: http://host.docker.internal:11434
ASISTENTE_OLLAMA_URL = env("ASISTENTE_OLLAMA_URL", default="")
ASISTENTE_MODELO = env("ASISTENTE_MODELO", default="qwen3:30b-a3b-instruct-2507-q4_K_M")
ASISTENTE_CONTEXTO = env.int("ASISTENTE_CONTEXTO", default=8192)  # tokens
ASISTENTE_TIMEOUT = env.int("ASISTENTE_TIMEOUT", default=300)  # seconds; CPU-only is slow
ASISTENTE_LIMITE_DIARIO = env.int("ASISTENTE_LIMITE_DIARIO", default=30)  # per person
ASISTENTE_MANTENER_CARGADO = env("ASISTENTE_MANTENER_CARGADO", default="60m")  # Ollama keep_alive

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

AUTH_USER_MODEL = "core.User"
LOGIN_URL = "login"
LOGIN_REDIRECT_URL = "home"
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

# Spanish first, ready for more languages (§1.8).
LANGUAGE_CODE = "es"
LANGUAGES = [("es", "Español")]
LOCALE_PATHS = [BASE_DIR / "locale"]
USE_I18N = True
TIME_ZONE = env("TIME_ZONE", default="UTC")
USE_TZ = True

STATIC_URL = "static/"
STATICFILES_DIRS = [BASE_DIR / "static"]
STATIC_ROOT = BASE_DIR / "staticfiles"
# Uploaded files are served only through views that check permissions; never
# expose MEDIA_ROOT directly.
MEDIA_URL = "media/"
DATA_UPLOAD_MAX_MEMORY_SIZE = 12 * 1024 * 1024
MEDIA_ROOT = BASE_DIR / "media"

vars().update(env.email_url("EMAIL_URL", default="consolemail://"))
DEFAULT_FROM_EMAIL = env("DEFAULT_FROM_EMAIL", default="no-reply@cordada.local")
