"""Copia de las citas en el Google Calendar del consultorio.

Cómo funciona (supuestos, ver docs/google-calendar.md):

- El programa es la fuente de verdad. Google Calendar es una copia para ver
  la agenda en el teléfono: lo que se cambie a mano en Google no vuelve al
  programa y se pisa en el siguiente cambio de la cita.
- Un solo calendario del consultorio. Cada evento lleva el nombre del
  paciente y del odontólogo, y un color por odontólogo.
- Se conecta con una "cuenta de servicio" de Google: un usuario robot con el
  que se comparte el calendario. No vence ni pide volver a iniciar sesión.
- Crear o mover una cita actualiza el evento; cancelarla lo borra del
  calendario; reactivarla lo vuelve a crear. "No asistió" y "atendida" quedan
  en el calendario con esa marca en el título.
- Si Google no responde, la cita se guarda igual y queda marcada con error;
  se reintenta desde la página Google Calendar (solo administrador) o con
  `python manage.py sincronizar_google_calendar`.

Sin las variables GOOGLE_CALENDAR_ID y GOOGLE_CALENDAR_CREDENCIALES no hace nada.
Las credenciales nunca van en el repositorio.
"""

import json
import logging
import threading
import uuid
from datetime import datetime
from pathlib import Path
from urllib.parse import quote

from django.conf import settings
from django.utils import timezone

log = logging.getLogger(__name__)

API = "https://www.googleapis.com/calendar/v3"
ALCANCE = "https://www.googleapis.com/auth/calendar.events"
ESPERA_SEGUNDOS = 10

_local = threading.local()


class ErrorGoogle(Exception):
    pass


def configurado():
    return bool(settings.GOOGLE_CALENDAR_ID and settings.GOOGLE_CALENDAR_CREDENCIALES)


def _datos_credenciales():
    """Lee la clave de la cuenta de servicio: ruta a un archivo .json o el JSON pegado."""
    valor = settings.GOOGLE_CALENDAR_CREDENCIALES.strip()
    try:
        if valor.startswith("{"):
            return json.loads(valor)
        return json.loads(Path(valor).expanduser().read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise ErrorGoogle(f"No se encuentra el archivo de credenciales: {valor}")
    except (ValueError, OSError) as e:
        raise ErrorGoogle(f"El archivo de credenciales no es un JSON válido ({e.__class__.__name__}).")


def correo_cuenta_servicio():
    """Correo del usuario robot, para mostrarle a Aaron con quién compartir el calendario."""
    try:
        return _datos_credenciales().get("client_email", "")
    except ErrorGoogle:
        return ""


def _sesion():
    """Sesión HTTP autorizada, una por hilo, reutilizada mientras no cambie la configuración."""
    clave = (settings.GOOGLE_CALENDAR_CREDENCIALES, settings.GOOGLE_CALENDAR_ID)
    if getattr(_local, "clave", None) != clave:
        try:
            from google.auth.transport.requests import AuthorizedSession
            from google.oauth2 import service_account
        except ImportError:  # pragma: no cover
            raise ErrorGoogle("Falta instalar google-auth y requests (pip install -r requirements.txt).")
        try:
            credenciales = service_account.Credentials.from_service_account_info(
                _datos_credenciales(), scopes=[ALCANCE]
            )
        except ValueError as e:
            raise ErrorGoogle(f"Las credenciales no son de una cuenta de servicio: {e}")
        _local.sesion, _local.clave = AuthorizedSession(credenciales), clave
    return _local.sesion


def _url_eventos(evento_id=None):
    url = f"{API}/calendars/{quote(settings.GOOGLE_CALENDAR_ID, safe='')}/events"
    return f"{url}/{evento_id}" if evento_id else url


def _pedir(metodo, url, **kwargs):
    try:
        r = _sesion().request(metodo, url, timeout=ESPERA_SEGUNDOS, **kwargs)
    except ErrorGoogle:
        raise
    except Exception as e:  # sin internet, DNS, token rechazado...
        raise ErrorGoogle(f"No se pudo conectar con Google: {e.__class__.__name__}: {e}"[:300])
    return r


def _error(r):
    try:
        detalle = r.json().get("error", {}).get("message", "")
    except ValueError:
        detalle = r.text[:200]
    if r.status_code in (403, 404):
        detalle += " ¿Está compartido el calendario con la cuenta de servicio, con permiso para hacer cambios?"
    return ErrorGoogle(f"Google respondió {r.status_code}: {detalle}"[:300])


# ------------------------------------------------------------------ eventos

ESTADOS_QUE_BORRAN = {"cancelada"}
MARCA_TITULO = {"atendida": "✓ ", "no_asistio": "No asistió · "}


def color_de(profesional):
    """Uno de los 11 colores de evento de Google, fijo para cada odontólogo."""
    return str(profesional.pk % 11 + 1) if profesional else None


def evento(cita):
    """Cuerpo del evento de Google para una cita."""
    zona = settings.TIME_ZONE
    odontologo = str(cita.profesional) if cita.profesional_id else "Sin odontólogo"
    titulo = f"{MARCA_TITULO.get(cita.estado, '')}{cita.paciente.nombre_completo} · {odontologo}"
    lineas = [f"Odontólogo: {odontologo}"]
    if cita.motivo and settings.GOOGLE_CALENDAR_DETALLE:
        lineas.append(f"Motivo: {cita.motivo}")
    lineas.append(f"Estado: {cita.get_estado_display()}")
    lineas.append(f"Cita creada en {settings.CONSULTORIO_NOMBRE}. Muévela o cancélala allí, no aquí.")
    cuerpo = {
        "summary": titulo,
        "description": "\n".join(lineas),
        "start": {"dateTime": timezone.localtime(cita.inicio).isoformat(), "timeZone": zona},
        "end": {"dateTime": timezone.localtime(cita.fin).isoformat(), "timeZone": zona},
        "status": "confirmed",
        "extendedProperties": {"private": {"pidg_cita": str(cita.pk)}},
    }
    color = color_de(cita.profesional)
    if color:
        cuerpo["colorId"] = color
    return cuerpo


def _guardar_estado(cita, estado, error=""):
    from .models import Cita

    cambios = {"google_estado": estado, "google_error": error[:300], "google_evento_id": cita.google_evento_id}
    if estado == "ok":
        cambios["google_sincronizado_en"] = timezone.now()
    # update() en vez de save(): no dispara de nuevo la sincronización.
    Cita.objects.filter(pk=cita.pk).update(**cambios)
    for campo, valor in cambios.items():
        setattr(cita, campo, valor)


def sincronizar(cita):
    """Deja el calendario igual que la cita. Devuelve True si quedó bien, False si hubo error.

    Nunca lanza excepciones: un problema con Google no debe impedir agendar.
    """
    if not configurado():
        return None
    try:
        if cita.estado in ESTADOS_QUE_BORRAN:
            if cita.google_evento_id:
                r = _pedir("DELETE", _url_eventos(cita.google_evento_id))
                if r.status_code not in (200, 204, 404, 410):
                    raise _error(r)
                # Un evento borrado no se puede volver a crear con el mismo id:
                # si la cita se reactiva, se crea uno nuevo.
                cita.google_evento_id = ""
        else:
            if not cita.google_evento_id:
                # Base32hex (0-9, a-v) como pide Google; el hex de un uuid cumple.
                cita.google_evento_id = uuid.uuid4().hex
            cuerpo = evento(cita)
            r = _pedir("PUT", _url_eventos(cita.google_evento_id), json=cuerpo)
            if r.status_code in (404, 410):  # todavía no existe: se crea con nuestro id
                r = _pedir("POST", _url_eventos(), json={**cuerpo, "id": cita.google_evento_id})
            if r.status_code >= 300:
                raise _error(r)
    except ErrorGoogle as e:
        log.warning("Google Calendar, cita %s: %s", cita.pk, e)
        _guardar_estado(cita, "error", str(e))
        return False
    _guardar_estado(cita, "ok")
    return True


def sincronizar_pendientes(todas=False):
    """Reintenta las citas de hoy en adelante que no están al día en Google.

    Con `todas=True` vuelve a enviar todas las de hoy en adelante (útil la
    primera vez que se conecta el calendario). Devuelve (bien, con_error).
    """
    from .models import Cita

    desde = timezone.make_aware(datetime.combine(timezone.localdate(), datetime.min.time()))
    citas = Cita.objects.filter(inicio__gte=desde).select_related("paciente", "profesional")
    if not todas:
        citas = citas.exclude(google_estado="ok")
    bien = mal = 0
    for cita in citas:
        if cita.estado in ESTADOS_QUE_BORRAN and not cita.google_evento_id:
            continue  # cancelada antes de llegar a Google: no hay nada que borrar
        if sincronizar(cita):
            bien += 1
        else:
            mal += 1
    return bien, mal


def probar_conexion():
    """Lee un evento del calendario para comprobar credenciales y permisos. Lanza ErrorGoogle si falla."""
    if not configurado():
        raise ErrorGoogle("Faltan GOOGLE_CALENDAR_ID o GOOGLE_CALENDAR_CREDENCIALES en la configuración del servidor.")
    r = _pedir("GET", _url_eventos(), params={"maxResults": 1})
    if r.status_code >= 300:
        raise _error(r)
    return True


def avisar_google(request, cita):
    """Muestra un aviso si la cita no llegó a Google Calendar (se guarda igual)."""
    if not configurado():
        return
    from django.contrib import messages

    cita.refresh_from_db(fields=["google_estado", "google_error"])
    if cita.google_estado == "error":
        messages.warning(
            request,
            "La cita quedó guardada, pero no se pudo copiar a Google Calendar. "
            "Se puede reintentar desde Google Calendar en el menú del administrador.",
        )
