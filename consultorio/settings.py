"""Configuración del proyecto Consultorio.

Los valores sensibles o que cambian entre equipos se leen de variables de
entorno (ver `.env.example`). Sin variables, arranca en modo desarrollo con
SQLite para poder probar en cualquier PC.

Producción: servidor pequeño en la nube con la base de datos gestionada
(ver docs/despliegue-nube.md). Cada PC del consultorio lo abre como app en su
propia ventana; la clave de la base solo vive en el servidor.
"""

import os
import sys
from pathlib import Path

import dj_database_url

BASE_DIR = Path(__file__).resolve().parent.parent


def _env_bool(nombre, por_defecto=False):
    valor = os.environ.get(nombre)
    if valor is None:
        return por_defecto
    return valor.strip().lower() in {"1", "true", "si", "sí", "yes", "on"}


DEBUG = _env_bool("DJANGO_DEBUG", True)

SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY", "")
if not SECRET_KEY:
    if not DEBUG:
        raise RuntimeError("Define DJANGO_SECRET_KEY en producción.")
    else:
        SECRET_KEY = "solo-para-desarrollo-no-usar-en-produccion"

ALLOWED_HOSTS = [
    h.strip()
    for h in os.environ.get("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1").split(",")
    if h.strip()
]
if DEBUG:
    # En la PC (desarrollo o red local): acepta también la IP de esta PC en la Wi-Fi,
    # para que el teléfono abra el QR de las firmas sin configurar nada.
    import socket as _socket

    try:
        with _socket.socket(_socket.AF_INET, _socket.SOCK_DGRAM) as _s:
            _s.connect(("10.255.255.255", 1))
            ALLOWED_HOSTS.append(_s.getsockname()[0])
    except OSError:
        pass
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
    "apps.firmas",
    "apps.recetas",
    "apps.tecnico",
    "apps.examenes",
    "apps.controles",
    "apps.inventario",
    "apps.gastos",
    "apps.avisos",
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
    "apps.caja.tasa_bcv.TasaDiariaMiddleware",
    "apps.avisos.reloj.AvisosMiddleware",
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
                "apps.cuentas.context_processors.zona_actual",
                "apps.avisos.context_processors.aviso_controles",
                "apps.avisos.context_processors.citas_sin_recordar",
            ],
            # Filtros hora, fecha_hora y rango_horas (12 h con a. m./p. m.) en todas las plantillas.
            "builtins": ["apps.cuentas.templatetags.formato"],
        },
    },
]

WSGI_APPLICATION = "consultorio.wsgi.application"

# Base de datos: DATABASE_URL=postgres://usuario:clave@host:5432/consultorio
# Sin DATABASE_URL se usa SQLite en la carpeta del proyecto (desarrollo).
if os.environ.get("DATABASE_URL"):
    DATABASES = {"default": dj_database_url.config(conn_max_age=600)}
else:
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": BASE_DIR / "db.sqlite3",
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
# Solo español: aunque el navegador o Windows estén en inglés, fechas y textos salen en español.
LANGUAGES = [("es", "Español")]
TIME_ZONE = os.environ.get("DJANGO_TIME_ZONE", "America/Caracas")
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATICFILES_DIRS = [BASE_DIR / "static"]
STATIC_ROOT = BASE_DIR / "staticfiles"

# Archivos clínicos (Rx, fotos). No se sirven públicamente: se entregan por
# una vista con permisos cuando se construya ese módulo.
MEDIA_URL = "media/"
MEDIA_ROOT = Path(os.environ.get("DJANGO_MEDIA_ROOT") or BASE_DIR / "media")

# Respaldos (comando `python manage.py respaldar`).
RESPALDOS_DIR = Path(
    os.environ.get("CONSULTORIO_RESPALDOS") or (MEDIA_ROOT.parent / "respaldos")
)
# Carpeta extra donde copiar cada respaldo (al correr el comando en una PC):
# disco externo o carpeta de Google Drive/OneDrive. Vacío = no se copia.
RESPALDO_EXTRA = os.environ.get("CONSULTORIO_RESPALDO_EXTRA", "")
RESPALDOS_CONSERVAR = int(os.environ.get("CONSULTORIO_RESPALDOS_CONSERVAR", "30"))

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# Datos del consultorio que aparecen en pantallas y presupuestos.
CONSULTORIO_NOMBRE = os.environ.get("CONSULTORIO_NOMBRE", "Palacios Iucci Dental Group")
CONSULTORIO_MONEDA = os.environ.get("CONSULTORIO_MONEDA", "USD")

# Tasa oficial EURO del BCV: se descarga sola una vez al día (ver apps/caja/tasa_bcv.py).
# Con TASA_BCV_AUTOMATICA=0 no se descarga nada y se escribe a mano. En las pruebas no se descarga.
TASA_BCV_AUTOMATICA = os.environ.get("TASA_BCV_AUTOMATICA", "1") == "1" and sys.argv[1:2] != ["test"]

# Avisos automáticos (recordatorio de cita el día antes, lista de controles cada mañana).
# Los envía un reloj dentro del programa; con AVISOS_AUTOMATICOS=0 solo con `manage.py enviar_avisos`.
AVISOS_AUTOMATICOS = os.environ.get("AVISOS_AUTOMATICOS", "1") == "1" and sys.argv[1:2] != ["test"]
CONSULTORIO_VALIDEZ_PRESUPUESTO_DIAS = int(os.environ.get("CONSULTORIO_VALIDEZ_PRESUPUESTO_DIAS", "30"))
# Código de país para los enlaces de WhatsApp cuando el teléfono se guardó
# sin él (por ejemplo 0414-1234567). Supuesto: Venezuela (58).
CONSULTORIO_CODIGO_PAIS = os.environ.get("CONSULTORIO_CODIGO_PAIS", "58")
# Dirección con la que los teléfonos abren el programa para firmar (código QR).
# Vacío = la misma con que se abrió en la PC. En la nube no hace falta; en red
# local, por ejemplo http://192.168.1.20:8000 (ver docs/firmas.md).
CONSULTORIO_URL_FIRMAS = os.environ.get("CONSULTORIO_URL_FIRMAS", "")

# Correo a los pacientes con su cita (opcional, ver docs/correo-citas.md).
# Vacío = no se envía nada y la casilla no aparece. Pensado para una cuenta
# Gmail del consultorio con "contraseña de aplicación" (gratis, ~500 correos
# al día). La clave nunca va en el repositorio.
CORREO_USUARIO = os.environ.get("CORREO_USUARIO", "")
CORREO_CLAVE = os.environ.get("CORREO_CLAVE", "").replace(" ", "")
EMAIL_HOST = os.environ.get("CORREO_SERVIDOR", "smtp.gmail.com")
EMAIL_PORT = int(os.environ.get("CORREO_PUERTO", "587"))
EMAIL_USE_TLS = EMAIL_PORT != 465
EMAIL_USE_SSL = EMAIL_PORT == 465
EMAIL_HOST_USER = CORREO_USUARIO
EMAIL_HOST_PASSWORD = CORREO_CLAVE
EMAIL_TIMEOUT = 15
DEFAULT_FROM_EMAIL = f"{CONSULTORIO_NOMBRE} <{CORREO_USUARIO}>" if CORREO_USUARIO else "webmaster@localhost"
# Datos que ve el paciente en el correo (nunca datos clínicos).
CONSULTORIO_DIRECCION = os.environ.get("CONSULTORIO_DIRECCION", "")
CONSULTORIO_TELEFONO = os.environ.get("CONSULTORIO_TELEFONO", "")
# Número al que se llama si algo falla con el programa (sale en Ayuda). Vacío: "número por definir".
CONSULTORIO_SOPORTE_TELEFONO = os.environ.get("CONSULTORIO_SOPORTE_TELEFONO") or "0412-3128017"
CONSULTORIO_INSTAGRAM = os.environ.get("CONSULTORIO_INSTAGRAM", "@pidentalgroup")
CONSULTORIO_MAPA = os.environ.get("CONSULTORIO_MAPA", "")  # enlace de Google Maps, opcional

# Sesión: se cierra al cerrar el navegador y a las 8 horas de inactividad.
SESSION_EXPIRE_AT_BROWSER_CLOSE = True
SESSION_COOKIE_AGE = 8 * 60 * 60
SESSION_SAVE_EVERY_REQUEST = True

# HTTPS: obligatorio en producción. DJANGO_HTTPS=false solo para pruebas
# locales con DEBUG apagado.
HTTPS = _env_bool("DJANGO_HTTPS", not DEBUG)

if not DEBUG:
    SECURE_CONTENT_TYPE_NOSNIFF = True
    # Siempre se sirven los estilos de la carpeta static/ actual, aunque en la PC quede una
    # copia vieja de collectstatic en staticfiles/ (ahí los de static/ tienen prioridad).
    WHITENOISE_USE_FINDERS = True

if HTTPS and not DEBUG:
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_SSL_REDIRECT = _env_bool("DJANGO_SSL_REDIRECT", True)
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    SECURE_HSTS_SECONDS = 60 * 60 * 24 * 30

# Tamaño máximo de cada archivo clínico (Rx, fotos, PDF).
CLINICA_MAX_ARCHIVO_MB = int(os.environ.get("CLINICA_MAX_ARCHIVO_MB", "20"))
