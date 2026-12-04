"""Configuración del proyecto Consultorio.

Los valores sensibles o que cambian entre equipos se leen de variables de
entorno (ver `.env.example`). Sin variables, arranca en modo desarrollo con
SQLite para poder probar en cualquier PC.

Hay dos formas de instalarlo con los mismos ajustes:
- Servidor en la red local del consultorio: `servidor.py` (ver
  docs/despliegue-red-local.md). Sin internet y sin costo mensual.
- Nube: render.yaml (ver docs/despliegue-nube.md), para más adelante.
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


DEBUG = _env_bool("DJANGO_DEBUG", True)

# Carpeta de datos del servidor local (base SQLite si no hay PostgreSQL,
# archivos clínicos, respaldos y la clave secreta). Vacía en la nube.
DATOS_DIR = Path(os.environ["CONSULTORIO_DATOS"]) if os.environ.get("CONSULTORIO_DATOS") else None


def _clave_guardada(carpeta):
    """Genera la clave secreta una sola vez y la guarda en la carpeta de datos."""
    from django.core.management.utils import get_random_secret_key

    archivo = carpeta / "clave_secreta.txt"
    if not archivo.exists():
        carpeta.mkdir(parents=True, exist_ok=True)
        archivo.write_text(get_random_secret_key())
    return archivo.read_text().strip()


SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY", "")
if not SECRET_KEY:
    if DATOS_DIR:
        SECRET_KEY = _clave_guardada(DATOS_DIR)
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
    "axes",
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
    "axes.middleware.AxesMiddleware",
]

AUTHENTICATION_BACKENDS = [
    "axes.backends.AxesStandaloneBackend",
    "django.contrib.auth.backends.ModelBackend",
]

# Bloqueo por intentos fallidos: 5 intentos seguidos bloquean ese usuario
# desde esa IP durante 30 minutos.
AXES_FAILURE_LIMIT = 5
AXES_COOLOFF_TIME = 0.5  # horas
AXES_LOCKOUT_PARAMETERS = [["username", "ip_address"]]
AXES_RESET_ON_SUCCESS = True
AXES_LOCKOUT_TEMPLATE = "registration/bloqueado.html"
AXES_IPWARE_PROXY_COUNT = int(os.environ.get("DJANGO_PROXY_COUNT", "0"))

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
# Sin DATABASE_URL se usa SQLite: en la carpeta de datos si hay una, si no en
# la del proyecto (desarrollo).
if os.environ.get("DATABASE_URL"):
    DATABASES = {"default": dj_database_url.config(conn_max_age=600)}
else:
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": (DATOS_DIR / "consultorio.sqlite3") if DATOS_DIR else BASE_DIR / "db.sqlite3",
            "OPTIONS": {"timeout": 20, "init_command": "PRAGMA journal_mode=WAL;"},
        }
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
MEDIA_ROOT = Path(
    os.environ.get("DJANGO_MEDIA_ROOT") or ((DATOS_DIR / "archivos") if DATOS_DIR else BASE_DIR / "media")
)

# Respaldos (comando `python manage.py respaldar`).
RESPALDOS_DIR = Path(
    os.environ.get("CONSULTORIO_RESPALDOS") or ((DATOS_DIR or BASE_DIR) / "respaldos")
)
# Carpeta extra donde copiar cada respaldo: disco externo, pendrive o una
# carpeta de Google Drive/OneDrive sincronizada. Vacío = no se copia.
RESPALDO_EXTRA = os.environ.get("CONSULTORIO_RESPALDO_EXTRA", "")
RESPALDOS_CONSERVAR = int(os.environ.get("CONSULTORIO_RESPALDOS_CONSERVAR", "30"))

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# Datos del consultorio que aparecen en pantallas y presupuestos.
CONSULTORIO_NOMBRE = os.environ.get("CONSULTORIO_NOMBRE", "Consultorio odontológico")
CONSULTORIO_MONEDA = os.environ.get("CONSULTORIO_MONEDA", "USD")
# Código de país para los enlaces de WhatsApp cuando el teléfono se guardó
# sin él (por ejemplo 0414-1234567). Supuesto: Venezuela (58).
CONSULTORIO_CODIGO_PAIS = os.environ.get("CONSULTORIO_CODIGO_PAIS", "58")

# Sesión: se cierra al cerrar el navegador y a las 8 horas de inactividad.
SESSION_EXPIRE_AT_BROWSER_CLOSE = True
SESSION_COOKIE_AGE = 8 * 60 * 60
SESSION_SAVE_EVERY_REQUEST = True

# HTTPS: obligatorio en la nube. En la red local se puede desactivar
# (DJANGO_HTTPS=false) porque el servidor no tiene certificado.
HTTPS = _env_bool("DJANGO_HTTPS", not DEBUG)

if not DEBUG:
    SECURE_CONTENT_TYPE_NOSNIFF = True
    WHITENOISE_USE_FINDERS = not STATIC_ROOT.exists()

if HTTPS and not DEBUG:
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_SSL_REDIRECT = _env_bool("DJANGO_SSL_REDIRECT", True)
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    SECURE_HSTS_SECONDS = 60 * 60 * 24 * 30

# Tamaño máximo de cada archivo clínico (Rx, fotos, PDF).
CLINICA_MAX_ARCHIVO_MB = int(os.environ.get("CLINICA_MAX_ARCHIVO_MB", "20"))
