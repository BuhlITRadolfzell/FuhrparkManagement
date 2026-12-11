"""Einstellungen für FuhrparkManagement.

Alle betriebsspezifischen Werte kommen aus Umgebungsvariablen (siehe .env.example).
"""

import ipaddress
import os
from pathlib import Path

import dj_database_url

BASE_DIR = Path(__file__).resolve().parent.parent


def env(name, default=None):
    return os.environ.get(name, default)


def env_bool(name, default=False):
    value = os.environ.get(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "ja", "on"}


def env_list(name, default=""):
    return [item.strip() for item in env(name, default).split(",") if item.strip()]


DEBUG = env_bool("DJANGO_DEBUG", False)
SECRET_KEY = env("DJANGO_SECRET_KEY")
if not SECRET_KEY:
    if DEBUG or env_bool("FUHRPARK_TESTS", False):
        SECRET_KEY = "nur-fuer-entwicklung-unsicher"
    else:
        raise RuntimeError("DJANGO_SECRET_KEY ist nicht gesetzt.")

# Öffentliche Adresse inklusive Port, z. B. https://fuhrpark.firma.de:8443
APP_BASIS_URL = env("APP_BASIS_URL", "http://localhost:8000").rstrip("/")

ALLOWED_HOSTS = env_list("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1")
CSRF_TRUSTED_ORIGINS = env_list("DJANGO_CSRF_TRUSTED_ORIGINS", APP_BASIS_URL)

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "rest_framework",
    "huey.contrib.djhuey",
    "fuhrpark",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "fuhrpark.middleware.ClientIpMiddleware",
    "fuhrpark.middleware.VerwaltungNurIntern",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "fuhrpark.auth.CookieVerlaengernMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"

DATABASES = {
    "default": dj_database_url.parse(
        env("DATABASE_URL", f"sqlite:///{BASE_DIR / 'db.sqlite3'}"), conn_max_age=60
    )
}

AUTHENTICATION_BACKENDS = [
    "fuhrpark.ldap.AdAdminBackend",
    "django.contrib.auth.backends.ModelBackend",
]

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
]

LANGUAGE_CODE = "de-de"
TIME_ZONE = "Europe/Berlin"
USE_I18N = True
USE_TZ = True

STATIC_URL = "/verwaltung-static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage"},
}
if DEBUG or env_bool("FUHRPARK_TESTS", False):
    STORAGES["staticfiles"] = {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"}

# Hochgeladene Dateien werden nie direkt ausgeliefert, sondern nur über geprüfte Views.
MEDIA_ROOT = Path(env("MEDIA_ROOT", BASE_DIR / "media"))
MEDIA_URL = "/nicht-oeffentlich/"
DATA_UPLOAD_MAX_MEMORY_SIZE = 30 * 1024 * 1024
FILE_UPLOAD_MAX_MEMORY_SIZE = 5 * 1024 * 1024

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

LOGIN_URL = "/verwaltung/login/"

# Sicherheit hinter dem Reverse Proxy (Caddy terminiert TLS)
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SESSION_COOKIE_SECURE = APP_BASIS_URL.startswith("https://")
CSRF_COOKIE_SECURE = SESSION_COOKIE_SECURE
SESSION_COOKIE_AGE = 8 * 60 * 60
X_FRAME_OPTIONS = "DENY"
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = "same-origin"

# Netze, aus denen die Verwaltung erreichbar ist (Standard: private Netze).
VERWALTUNG_NETZE = [
    ipaddress.ip_network(n)
    for n in env_list(
        "VERWALTUNG_NETZE", "127.0.0.0/8,10.0.0.0/8,172.16.0.0/12,192.168.0.0/16,::1/128,fc00::/7"
    )
]
# Anzahl vertrauenswürdiger Proxies vor Django (Caddy = 1). 0 = REMOTE_ADDR verwenden.
VERTRAUTE_PROXIES = int(env("VERTRAUTE_PROXIES", "1"))

# Gerätebindung
GERAET_COOKIE_NAME = "fp_geraet"
GERAET_COOKIE_TAGE = 365
GERAET_BINDUNG_LINK_MINUTEN = 30

# Mail
EMAIL_BACKEND = env("EMAIL_BACKEND", "django.core.mail.backends.smtp.EmailBackend")
EMAIL_HOST = env("EMAIL_HOST", "localhost")
EMAIL_PORT = int(env("EMAIL_PORT", "25"))
EMAIL_HOST_USER = env("EMAIL_HOST_USER", "")
EMAIL_HOST_PASSWORD = env("EMAIL_HOST_PASSWORD", "")
EMAIL_USE_TLS = env_bool("EMAIL_USE_TLS", False)
EMAIL_USE_SSL = env_bool("EMAIL_USE_SSL", False)
EMAIL_TIMEOUT = 30
DEFAULT_FROM_EMAIL = env("DEFAULT_FROM_EMAIL", "Fuhrpark <fuhrpark@localhost>")

# Active Directory
LDAP = {
    "URL": env("LDAP_URL", ""),  # z. B. ldaps://dc01.firma.local
    "BIND_DN": env("LDAP_BIND_DN", ""),
    "BIND_PASSWORT": env("LDAP_BIND_PASSWORT", ""),
    "BASIS_DN": env("LDAP_BASIS_DN", ""),  # z. B. DC=firma,DC=local
    "GRUPPE_MITARBEITER": env("LDAP_GRUPPE_MITARBEITER", ""),  # DN der Gruppe "Fuhrpark Mitarbeiter"
    "GRUPPE_ADMIN": env("LDAP_GRUPPE_ADMIN", ""),  # DN der Gruppe "Fuhrpark Admin"
    "UPN_SUFFIX": env("LDAP_UPN_SUFFIX", ""),  # z. B. firma.local
    "ZERTIFIKAT_PRUEFEN": env_bool("LDAP_ZERTIFIKAT_PRUEFEN", True),
}

# Hintergrundjobs
HUEY = {
    "huey_class": "huey.RedisHuey",
    "name": "fuhrpark",
    "url": env("REDIS_URL", "redis://localhost:6379/0"),
    "immediate": env_bool("HUEY_SOFORT", DEBUG),
    "utc": False,
    "consumer": {"workers": 2, "worker_type": "thread"},
}

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": ["fuhrpark.auth.GeraetAuthentication"],
    "DEFAULT_PERMISSION_CLASSES": ["fuhrpark.auth.IstMitarbeiter"],
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
    "DEFAULT_THROTTLE_RATES": {
        "namenssuche": "60/hour",
        "bindung": "5/hour",
        "standard": "600/hour",
    },
    "UNAUTHENTICATED_USER": None,
}

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {"console": {"class": "logging.StreamHandler"}},
    "root": {"handlers": ["console"], "level": env("LOG_LEVEL", "INFO")},
}
