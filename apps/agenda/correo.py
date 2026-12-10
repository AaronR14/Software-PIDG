"""Correo al paciente con su cita, para que la guarde en su calendario.

Cómo funciona (supuestos, ver docs/correo-citas.md):

- Es opcional por cita: casilla «Enviar la cita por correo al paciente».
- Se envía al agendar, al cambiar fecha, hora u odontólogo, y al cancelar.
  Confirmar, marcar atendida o «no asistió», o cambiar el motivo o las notas
  no envía nada.
- El correo lleva solo fecha, hora, odontólogo y datos del consultorio
  (dirección, teléfono). Nunca el motivo ni datos clínicos.
- Trae un archivo .ics (sirve en iPhone, Outlook, Gmail y casi cualquier
  calendario) y botones «Agregar a Google Calendar» y «Agregar a Outlook».
  El .ics de un cambio o una cancelación reemplaza al anterior en el
  calendario del paciente (mismo UID, SEQUENCE mayor).
- No hay respuestas automáticas: si el paciente responde, el correo llega a
  la bandeja del consultorio y lo contesta una persona.
- Si el envío falla (sin internet, clave mal puesta), la cita se guarda
  igual y sale un aviso.

Sin CORREO_USUARIO y CORREO_CLAVE no hace nada y la casilla no aparece.
"""

import logging
import smtplib
from datetime import timezone as tz
from urllib.parse import urlencode

from django.conf import settings
from django.core.mail import EmailMultiAlternatives
from django.template.loader import render_to_string
from django.utils import timezone
from django.utils.formats import date_format

from .models import EstadoCita

log = logging.getLogger(__name__)

ACTIVAS = {EstadoCita.AGENDADA, EstadoCita.CONFIRMADA}
NUEVA, CAMBIO, CANCELADA = "nueva", "cambio", "cancelada"
# El día antes, automático (apps/avisos). No cambia la cita: el .ics es el mismo.
RECORDATORIO = "recordatorio"


class ErrorCorreo(Exception):
    pass


def configurado():
    return bool(settings.CORREO_USUARIO and settings.CORREO_CLAVE)


# ------------------------------------------------------------ qué enviar


def foto(cita):
    """Lo que importa de la cita antes de un cambio, para saber si hay que avisar."""
    if not cita.pk:
        return None
    return {
        "inicio": cita.inicio, "fin": cita.fin, "profesional_id": cita.profesional_id,
        "profesional": cita.profesional if cita.profesional_id else None,
        "estado": cita.estado, "enviar": cita.enviar_correo, "enviado": cita.correo_enviado_en,
        "error": cita.correo_error, "motivo": cita.motivo, "paciente_id": cita.paciente_id,
    }


def que_avisar(cita, antes=None):
    """NUEVA, CAMBIO, CANCELADA o None (no hay que enviar nada)."""
    if not cita.enviar_correo:
        return None
    activa = cita.estado in ACTIVAS
    if antes is None:
        return NUEVA if activa else None
    estaba = antes["estado"] in ACTIVAS
    if not activa:
        # Solo se avisa la cancelación de una cita que el paciente ya recibió.
        if cita.estado == EstadoCita.CANCELADA and estaba and antes["enviado"]:
            return CANCELADA
        return None
    if not estaba or not antes["enviar"] or not antes["enviado"]:
        return NUEVA  # reactivada, casilla recién marcada o el envío anterior falló
    if (antes["inicio"], antes["fin"], antes["profesional_id"]) != (cita.inicio, cita.fin, cita.profesional_id):
        return CAMBIO
    if antes.get("error"):
        return NUEVA  # el último envío falló: guardar de nuevo lo reintenta
    return None


# ------------------------------------------------------------ contenido


def _fecha(dt):
    local = timezone.localtime(dt)
    return date_format(local, r"l j \d\e F \d\e Y").capitalize()


def _hora(dt):
    local = timezone.localtime(dt)
    h = local.hour % 12 or 12
    return f"{h}:{local:%M} {'a. m.' if local.hour < 12 else 'p. m.'}"


def _utc(dt):
    return dt.astimezone(tz.utc).strftime("%Y%m%dT%H%M%SZ")


def _iso_utc(dt):
    return dt.astimezone(tz.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _titulo_evento():
    return f"Cita odontológica · {settings.CONSULTORIO_NOMBRE}"


def _detalle_evento(cita):
    lineas = []
    if cita.profesional_id:
        lineas.append(f"Con {cita.profesional}.")
    if settings.CONSULTORIO_TELEFONO:
        lineas.append(f"Para cambiarla, responda el correo o llame al {settings.CONSULTORIO_TELEFONO}.")
    else:
        lineas.append("Para cambiarla, responda el correo del consultorio.")
    return "\n".join(lineas)


def enlace_google(cita):
    datos = {
        "action": "TEMPLATE",
        "text": _titulo_evento(),
        "dates": f"{_utc(cita.inicio)}/{_utc(cita.fin)}",
        "details": _detalle_evento(cita),
        "ctz": settings.TIME_ZONE,
    }
    if settings.CONSULTORIO_DIRECCION:
        datos["location"] = settings.CONSULTORIO_DIRECCION
    return "https://calendar.google.com/calendar/render?" + urlencode(datos)


def enlace_outlook(cita):
    datos = {
        "path": "/calendar/action/compose",
        "rru": "addevent",
        "subject": _titulo_evento(),
        "startdt": _iso_utc(cita.inicio),
        "enddt": _iso_utc(cita.fin),
        "body": _detalle_evento(cita),
    }
    if settings.CONSULTORIO_DIRECCION:
        datos["location"] = settings.CONSULTORIO_DIRECCION
    return "https://outlook.live.com/calendar/0/deeplink/compose?" + urlencode(datos)


def _escapar_ics(texto):
    return (texto.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,")
            .replace("\r\n", "\\n").replace("\n", "\\n"))


def _doblar(linea):
    """Corta las líneas del .ics a 75 bytes como pide el estándar (RFC 5545)."""
    datos = linea.encode("utf-8")
    if len(datos) <= 75:
        return linea
    partes, actual, limite = [], b"", 75
    for caracter in linea:
        c = caracter.encode("utf-8")
        if len(actual) + len(c) > limite:
            partes.append(actual.decode("utf-8"))
            actual, limite = b"", 74  # las siguientes empiezan con un espacio
        actual += c
    partes.append(actual.decode("utf-8"))
    return "\r\n ".join(partes)


def uid(cita):
    usuario, _, dominio = settings.CORREO_USUARIO.lower().rpartition("@")
    return f"cita-{cita.pk}.{usuario or 'pidg'}@{dominio or 'consultorio'}"


def ics(cita, cancelar=False):
    """Archivo .ics de la cita. Con `cancelar=True`, el que la quita del calendario del paciente."""
    lineas = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//Palacios Iucci Dental Group//Agenda//ES",
        "CALSCALE:GREGORIAN",
        f"METHOD:{'CANCEL' if cancelar else 'PUBLISH'}",
        "BEGIN:VEVENT",
        f"UID:{uid(cita)}",
        f"SEQUENCE:{cita.correo_secuencia}",
        f"DTSTAMP:{_utc(timezone.now())}",
        f"DTSTART:{_utc(cita.inicio)}",
        f"DTEND:{_utc(cita.fin)}",
        f"SUMMARY:{_escapar_ics(_titulo_evento())}",
        f"DESCRIPTION:{_escapar_ics(_detalle_evento(cita))}",
    ]
    if settings.CONSULTORIO_DIRECCION:
        lineas.append(f"LOCATION:{_escapar_ics(settings.CONSULTORIO_DIRECCION)}")
    if settings.CORREO_USUARIO:
        nombre = settings.CONSULTORIO_NOMBRE.replace('"', "")
        lineas.append(f'ORGANIZER;CN="{nombre}":mailto:{settings.CORREO_USUARIO}')
    lineas.append(f"STATUS:{'CANCELLED' if cancelar else 'CONFIRMED'}")
    if not cancelar:
        lineas += ["BEGIN:VALARM", "ACTION:DISPLAY", "TRIGGER:-P1D",
                   f"DESCRIPTION:{_escapar_ics('Mañana: ' + _titulo_evento())}", "END:VALARM"]
    lineas += ["END:VEVENT", "END:VCALENDAR"]
    return "\r\n".join(_doblar(linea) for linea in lineas) + "\r\n"


def cuando(cita):
    """«mañana», «hoy» o «el lunes 14 de diciembre», según cuánto falta para la cita."""
    dia = timezone.localtime(cita.inicio).date()
    faltan = (dia - timezone.localdate()).days
    if faltan == 0:
        return "hoy"
    if faltan == 1:
        return "mañana"
    return "el " + date_format(dia, r"l j \d\e F")


def asunto(cita, tipo):
    dia = date_format(timezone.localtime(cita.inicio), r"l j \d\e F")
    cuando_ = f"{dia}, {_hora(cita.inicio)}"
    if tipo == RECORDATORIO:
        return f"Recordatorio: su cita es {cuando(cita)}, {_hora(cita.inicio)}"
    if tipo == CANCELADA:
        return f"Cita cancelada: {cuando_}"
    if tipo == CAMBIO:
        return f"Su cita cambió: ahora el {cuando_}"
    return f"Su cita en {settings.CONSULTORIO_NOMBRE}: {cuando_}"


def contexto(cita, tipo, antes=None):
    anterior = None
    if tipo == CAMBIO and antes:
        anterior = {
            "fecha": _fecha(antes["inicio"]), "hora": _hora(antes["inicio"]),
            "profesional": antes["profesional"] if antes["profesional_id"] != cita.profesional_id else None,
        }
    return {
        "tipo": tipo,
        "cuando": cuando(cita),
        "paciente": cita.paciente.nombres,
        "fecha": _fecha(cita.inicio),
        "hora": _hora(cita.inicio),
        "hora_fin": _hora(cita.fin),
        "profesional": cita.profesional if cita.profesional_id else None,
        "anterior": anterior,
        "consultorio": settings.CONSULTORIO_NOMBRE,
        "direccion": settings.CONSULTORIO_DIRECCION,
        "telefono": settings.CONSULTORIO_TELEFONO,
        "mapa": settings.CONSULTORIO_MAPA,
        "enlace_google": enlace_google(cita) if tipo != CANCELADA else "",
        "enlace_outlook": enlace_outlook(cita) if tipo != CANCELADA else "",
    }


def mensaje(cita, tipo, antes=None):
    """El correo listo para enviar (EmailMultiAlternatives), sin enviarlo."""
    ctx = contexto(cita, tipo, antes)
    correo = EmailMultiAlternatives(
        subject=asunto(cita, tipo),
        body=render_to_string("agenda/correo/cita.txt", ctx),
        from_email=settings.DEFAULT_FROM_EMAIL,
        to=[cita.paciente.email],
        reply_to=[settings.CORREO_USUARIO] if settings.CORREO_USUARIO else None,
    )
    correo.attach_alternative(render_to_string("agenda/correo/cita.html", ctx), "text/html")
    metodo = "CANCEL" if tipo == CANCELADA else "PUBLISH"
    correo.attach("cita.ics", ics(cita, cancelar=tipo == CANCELADA), f"text/calendar; charset=utf-8; method={metodo}")
    return correo


# ------------------------------------------------------------ envío


def enviar(cita, tipo, antes=None):
    """Envía el correo. Devuelve True si salió, False si falló. Nunca lanza excepciones."""
    from .models import Cita

    cita.correo_secuencia += 1
    try:
        mensaje(cita, tipo, antes).send()
    except (smtplib.SMTPException, OSError) as e:
        error = _explicar(e)
        log.warning("Correo de la cita %s: %s", cita.pk, error)
        cambios = {"correo_error": error[:300], "correo_secuencia": cita.correo_secuencia}
        ok = False
    else:
        cambios = {"correo_error": "", "correo_enviado_en": timezone.now(), "correo_secuencia": cita.correo_secuencia}
        ok = True
    Cita.objects.filter(pk=cita.pk).update(**cambios)
    for campo, valor in cambios.items():
        setattr(cita, campo, valor)
    return ok


def _explicar(e):
    if isinstance(e, smtplib.SMTPAuthenticationError):
        return ("El servidor de correo rechazó el usuario o la contraseña. Revisa CORREO_USUARIO y que "
                "CORREO_CLAVE sea una contraseña de aplicación de Google.")
    if isinstance(e, smtplib.SMTPRecipientsRefused):
        return "La dirección de correo del paciente no es válida."
    return f"No se pudo enviar el correo: {e.__class__.__name__}: {e}"


def avisar(request, cita, antes=None):
    """Envía el correo si corresponde y deja un mensaje en pantalla con el resultado."""
    if not configurado():
        return
    tipo = que_avisar(cita, antes)
    if not tipo:
        return
    from django.contrib import messages

    nombre = cita.paciente.nombre_completo
    if not cita.paciente.email:
        messages.warning(request, f"No se envió el correo: {nombre} no tiene correo registrado en su ficha.")
        return
    if enviar(cita, tipo, antes):
        que = {NUEVA: "la cita", CAMBIO: "el cambio de la cita", CANCELADA: "la cancelación"}[tipo]
        messages.success(request, f"Se envió {que} por correo a {cita.paciente.email}.")
    else:
        messages.warning(request, f"La cita quedó guardada, pero el correo no salió. {cita.correo_error}")


def probar(destino):
    """Envía un correo de prueba. Lanza ErrorCorreo con una explicación si falla."""
    if not configurado():
        raise ErrorCorreo("Faltan CORREO_USUARIO y CORREO_CLAVE en la configuración del servidor.")
    correo = EmailMultiAlternatives(
        subject=f"Prueba de correo · {settings.CONSULTORIO_NOMBRE}",
        body=("Si lees esto, el programa del consultorio ya puede enviar las citas por correo a los pacientes.\n"),
        from_email=settings.DEFAULT_FROM_EMAIL,
        to=[destino],
    )
    try:
        correo.send()
    except (smtplib.SMTPException, OSError) as e:
        raise ErrorCorreo(_explicar(e))
