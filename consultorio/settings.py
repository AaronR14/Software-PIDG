"""Configuración del proyecto Consultorio.

Los valores sensibles o que cambian entre equipos se leen de variables de
entorno (ver `.env.example`). Sin variables, arranca en modo desarrollo con
SQLite para poder probar en cualquier PC.
"""

import os
from pathlib import Path

import dj_database_url

BASE_DIR = Path(__file__).resolve().parent.parent


def _env_bool(nombre, por_defecto=False):
    valor = os.environ.get(nombre)
    if valor is None:
        return por_defecto
    return valor.strip().lower() in {"1", "true", "si", "sí", "yes", "on"}


# Modo escritorio: lo activa `escritorio.py`. Todo queda en una carpeta de
# datos del PC (base SQLite, archivos, respaldos), sin internet.
ESCRITORIO = _env_bool("CONSULTORIO_ESCRITORIO", False)
DATOS_DIR = Path(os.environ.get("CONSULTORIO_DATOS", BASE_DIR))

DEBUG = False if ESCRITORIO else _env_bool("DJANGO_DEBUG", True)


def _clave_local():
    """En escritorio la clave secreta se genera una vez y se guarda en la carpeta de datos."""
    from django.core.management.utils import get_random_secret_key

    archivo = DATOS_DIR / ".clave_secreta"
    if not archivo.exists():
        DATOS_DIR.mkdir(parents=True, exist_ok=True)
        archivo.write_text(get_random_secret_key())
    return archivo.read_text().strip()


SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY", "")
if not SECRET_KEY:
    if ESCRITORIO:
        SECRET_KEY = _clave_local()
    elif not DEBUG:
        raise RuntimeError("Define DJANGO_SECRET_KEY en producción.")
    else:
        SECRET_KEY = "solo-para-desarrollo-no-usar-en-produccion"

ALLOWED_HOSTS = [
    h.strip()
    for h in os.environ.get("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1").split(",")
    if h.strip()
]
CSRF_TRUSTED_ORIGINS = [
    o.strip() for o in os.environ.get("DJANGO_CSRF_TRUSTED_ORIGINS", "").split(",") if o.strip()
]

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    # Apps del consultorio
    "apps.cuentas",
    "apps.pacientes",
    "apps.agenda",
    "apps.clinica",
    "apps.caja",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.locale.LocaleMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "consultorio.urls"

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
                "apps.cuentas.context_processors.consultorio",
            ],
        },
    },
]

WSGI_APPLICATION = "consultorio.wsgi.application"

# Base de datos: DATABASE_URL=postgres://usuario:clave@host:5432/consultorio
# Sin DATABASE_URL se usa SQLite local (solo para desarrollo).
DATABASES = {
    "default": dj_database_url.config(
        default=f"sqlite:///{BASE_DIR / 'db.sqlite3'}",
        conn_max_age=600,
    )
}

if ESCRITORIO and not os.environ.get("DATABASE_URL"):
    # Ruta directa para que funcione también con rutas de Windows.
    DATABASES["default"] = {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": DATOS_DIR / "consultorio.sqlite3",
        "OPTIONS": {"timeout": 20, "init_command": "PRAGMA journal_mode=WAL;"},
    }

AUTH_USER_MODEL = "cuentas.Usuario"
LOGIN_URL = "login"
LOGIN_REDIRECT_URL = "inicio"
LOGOUT_REDIRECT_URL = "login"

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

# Idioma y zona horaria (supuesto: Venezuela; cámbialo con DJANGO_TIME_ZONE).
LANGUAGE_CODE = "es"
TIME_ZONE = os.environ.get("DJANGO_TIME_ZONE", "America/Caracas")
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATICFILES_DIRS = [BASE_DIR / "static"]
STATIC_ROOT = BASE_DIR / "staticfiles"

# Archivos clínicos (Rx, fotos). No se sirven públicamente: se entregan por
# una vista con permisos cuando se construya ese módulo.
MEDIA_URL = "media/"
MEDIA_ROOT = Path(os.environ.get("DJANGO_MEDIA_ROOT", DATOS_DIR / "archivos" if ESCRITORIO else BASE_DIR / "media"))
RESPALDOS_DIR = DATOS_DIR / "respaldos"

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# Datos del consultorio que aparecen en pantallas y presupuestos.
CONSULTORIO_NOMBRE = os.environ.get("CONSULTORIO_NOMBRE", "Consultorio odontológico")
CONSULTORIO_MONEDA = os.environ.get("CONSULTORIO_MONEDA", "USD")

# Sesión: se cierra al cerrar el navegador y a las 8 horas de inactividad.
SESSION_EXPIRE_AT_BROWSER_CLOSE = True
SESSION_COOKIE_AGE = 8 * 60 * 60
SESSION_SAVE_EVERY_REQUEST = True

if ESCRITORIO:
    # Solo escucha en este PC (o en la red local si se abre con --red).
    ALLOWED_HOSTS = ["*"]
    WHITENOISE_USE_FINDERS = True
    STATIC_ROOT = None  # los estáticos se sirven desde el código, sin collectstatic
elif not DEBUG:
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_SSL_REDIRECT = _env_bool("DJANGO_SSL_REDIRECT", True)
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    SECURE_HSTS_SECONDS = 60 * 60 * 24 * 30
    SECURE_CONTENT_TYPE_NOSNIFF = True
