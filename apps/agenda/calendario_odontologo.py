"""Las citas de cada odontólogo, solas en el calendario de su teléfono.

Cómo funciona (ver docs/calendario-odontologos.md):

- Cada odontólogo puede tener un «correo de su calendario» (su Gmail o iCloud).
  El administrador lo pone en el menú Correo, y puede apagarlo por odontólogo.
- Al agendar una cita de ese odontólogo, el programa le manda desde el correo
  del consultorio una invitación de calendario (.ics, METHOD:REQUEST). Google
  Calendar y el calendario del iPhone la agregan solos.
- Si la cita cambia de fecha, hora, paciente o motivo, se manda otra invitación
  con el mismo UID y SEQUENCE mayor: el evento se mueve, no se duplica.
- Si cambia de odontólogo, al anterior se le quita (METHOD:CANCEL) y al nuevo
  se le agrega. Si se cancela, se le quita.
- Confirmar, marcar atendida o «no asistió» no cambia nada en su calendario.
- Lleva nombre del paciente y motivo (es para uso interno), nunca antecedentes,
  diagnósticos ni montos.
- No hay casilla nueva al agendar: va solo si el odontólogo tiene el correo
  puesto y activo.
- Si el envío falla, la cita se guarda igual y sale un aviso; guardar la cita
  de nuevo lo reintenta.

Sin CORREO_USUARIO y CORREO_CLAVE no hace nada.
"""

import logging
import smtplib
from datetime import timedelta

from django.conf import settings
from django.core.mail import EmailMultiAlternatives
from django.utils import timezone

from . import correo as correo_paciente
from .correo import _doblar, _escapar_ics, _fecha, _hora, _utc, configurado
from .models import EstadoCita

log = logging.getLogger(__name__)

ACTIVAS = {EstadoCita.AGENDADA, EstadoCita.CONFIRMADA}


def uid(cita):
    """Distinto del UID del correo al paciente: si alguien prueba con su propio correo, no se pisan."""
    usuario, _, dominio = settings.CORREO_USUARIO.lower().rpartition("@")
    return f"cita-{cita.pk}-odontologo.{usuario or 'pidg'}@{dominio or 'consultorio'}"


def titulo(cita):
    partes = [cita.paciente.nombre_completo]
    if cita.motivo:
        partes.append(cita.motivo)
    return " · ".join(partes)


def _detalle(cita):
    lineas = [f"Paciente: {cita.paciente.nombre_completo}"]
    if cita.motivo:
        lineas.append(f"Motivo: {cita.motivo}")
    lineas.append(f"Agendada en el programa de {settings.CONSULTORIO_NOMBRE}. "
                  "Los cambios se hacen allá; aquí se actualizan solos.")
    return "\n".join(lineas)


def ics(cita, destino, nombre, cancelar=False):
    """Invitación (o cancelación) para el calendario del odontólogo."""
    consultorio = settings.CONSULTORIO_NOMBRE.replace('"', "")
    nombre = str(nombre).replace('"', "")
    lineas = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//Palacios Iucci Dental Group//Agenda odontologos//ES",
        "CALSCALE:GREGORIAN",
        f"METHOD:{'CANCEL' if cancelar else 'REQUEST'}",
        "BEGIN:VEVENT",
        f"UID:{uid(cita)}",
        f"SEQUENCE:{cita.calendario_secuencia}",
        f"DTSTAMP:{_utc(timezone.now())}",
        f"DTSTART:{_utc(cita.inicio)}",
        f"DTEND:{_utc(cita.fin)}",
        f"SUMMARY:{_escapar_ics(titulo(cita))}",
        f"DESCRIPTION:{_escapar_ics(_detalle(cita))}",
    ]
    if settings.CONSULTORIO_DIRECCION:
        lineas.append(f"LOCATION:{_escapar_ics(settings.CONSULTORIO_DIRECCION)}")
    lineas += [
        f'ORGANIZER;CN="{consultorio}":mailto:{settings.CORREO_USUARIO}',
        # Aceptada de antemano y sin pedir respuesta: es su propia agenda.
        f'ATTENDEE;CN="{nombre}";ROLE=REQ-PARTICIPANT;PARTSTAT=ACCEPTED;RSVP=FALSE:mailto:{destino}',
        f"STATUS:{'CANCELLED' if cancelar else 'CONFIRMED'}",
        "TRANSP:OPAQUE",
        "END:VEVENT",
        "END:VCALENDAR",
    ]
    return "\r\n".join(_doblar(linea) for linea in lineas) + "\r\n"


def mensaje(cita, destino, nombre, cancelar=False):
    cuando = f"{_fecha(cita.inicio)}, {_hora(cita.inicio)} a {_hora(cita.fin)}"
    if cancelar:
        asunto = f"Cita quitada de tu agenda: {cita.paciente.nombre_completo}, {_hora(cita.inicio)}"
        cuerpo = (f"Esta cita ya no está en tu agenda (se canceló o pasó a otro odontólogo):\n\n"
                  f"{titulo(cita)}\n{cuando}\n\nTu calendario la quita solo.\n")
    else:
        asunto = f"Cita en tu agenda: {cita.paciente.nombre_completo}, {_hora(cita.inicio)}"
        cuerpo = (f"{titulo(cita)}\n{cuando}\n\n"
                  "Tu calendario la agrega solo. Si la cita se mueve o se cancela en el programa, "
                  "te llega otro correo y tu calendario se actualiza.\n")
    metodo = "CANCEL" if cancelar else "REQUEST"
    datos = ics(cita, destino, nombre, cancelar)
    m = EmailMultiAlternatives(subject=asunto, body=cuerpo, from_email=settings.DEFAULT_FROM_EMAIL, to=[destino])
    # Gmail y Apple reconocen la invitación en esta parte; el adjunto es para los demás calendarios.
    m.attach_alternative(datos, f"text/calendar; charset=utf-8; method={metodo}")
    m.attach("invite.ics", datos, f"application/ics; method={metodo}")
    return m


# ------------------------------------------------------------ qué enviar


def _cambio_algo(cita, antes):
    if antes is None:
        return True
    return (antes["inicio"], antes["fin"], antes.get("motivo"), antes.get("paciente_id")) != (
        cita.inicio, cita.fin, cita.motivo, cita.paciente_id)


def _nombre_de(direccion):
    from apps.cuentas.models import Usuario

    return Usuario.objects.filter(correo_calendario__iexact=direccion).first() or ""


def planear(cita, antes=None):
    """Lista de envíos [(correo, nombre, cancelar)] que corresponde hacer."""
    envios = []
    previo = cita.calendario_enviado_a
    prof = cita.profesional if cita.profesional_id else None
    destino = prof.destino_calendario if prof else ""

    if cita.estado not in ACTIVAS:
        if cita.estado == EstadoCita.CANCELADA and previo:
            envios.append((previo, _nombre_de(previo), True))
        return envios  # atendida o no asistió: se queda en su calendario como estaba
    if previo and previo != destino:
        envios.append((previo, _nombre_de(previo), True))  # cambió de odontólogo, o este apagó su calendario
    if destino and (previo != destino or cita.calendario_error or _cambio_algo(cita, antes)):
        envios.append((destino, prof, False))
    return envios


# ------------------------------------------------------------ envío


def _guardar(cita, **cambios):
    from .models import Cita

    Cita.objects.filter(pk=cita.pk).update(**cambios)
    for campo, valor in cambios.items():
        setattr(cita, campo, valor)


def _enviar_uno(cita, destino, nombre, cancelar):
    """Devuelve "" si salió, o la explicación del error."""
    cita.calendario_secuencia += 1
    try:
        mensaje(cita, destino, nombre or destino, cancelar).send()
    except (smtplib.SMTPException, OSError) as e:
        error = correo_paciente._explicar(e)
        if isinstance(e, smtplib.SMTPRecipientsRefused):
            error = "El correo del calendario del odontólogo no es válido."
        log.warning("Calendario del odontólogo, cita %s: %s", cita.pk, error)
        _guardar(cita, calendario_secuencia=cita.calendario_secuencia, calendario_error=error[:300])
        return error
    cambios = {"calendario_secuencia": cita.calendario_secuencia, "calendario_error": ""}
    cambios["calendario_enviado_a"] = "" if cancelar else destino
    _guardar(cita, **cambios)
    return ""


def sincronizar(cita, antes=None):
    """Hace los envíos que tocan. Devuelve [(correo, nombre, cancelar, error)]. Nunca lanza excepciones."""
    if not configurado() or not cita.pk:
        return []
    hechos = []
    for destino, nombre, cancelar in planear(cita, antes):
        hechos.append((destino, nombre, cancelar, _enviar_uno(cita, destino, nombre, cancelar)))
    return hechos


def avisar(request, cita, antes=None):
    """Sincroniza y deja un mensaje en pantalla con el resultado."""
    from django.contrib import messages

    for destino, nombre, cancelar, error in sincronizar(cita, antes):
        quien = nombre or destino
        if error:
            messages.warning(request, f"La cita quedó guardada, pero no llegó al calendario de {quien}. {error}")
        elif cancelar:
            messages.info(request, f"Se quitó la cita del calendario de {quien}.")
        else:
            messages.success(request, f"La cita se envió al calendario de {quien}.")


def pendientes(odontologo):
    """Citas futuras activas de este odontólogo que todavía no están en su calendario."""
    from .models import Cita

    destino = odontologo.destino_calendario
    if not destino:
        return Cita.objects.none()
    return (Cita.objects.filter(profesional=odontologo, inicio__gte=timezone.now(), estado__in=ACTIVAS)
            .exclude(calendario_enviado_a=destino, calendario_error="").select_related("paciente", "profesional"))


def enviar_pendientes(odontologo):
    """Manda al calendario sus citas ya agendadas. Devuelve (enviadas, errores)."""
    enviadas, errores = 0, []
    for cita in pendientes(odontologo):
        for _, _, _, error in sincronizar(cita):
            if error:
                errores.append(error)
            else:
                enviadas += 1
    return enviadas, errores


def prueba(odontologo):
    """Correo de prueba con un evento de 30 minutos dentro de una hora. Lanza correo.ErrorCorreo."""
    if not configurado():
        raise correo_paciente.ErrorCorreo("Faltan CORREO_USUARIO y CORREO_CLAVE en la configuración del servidor.")
    destino = odontologo.correo_calendario.strip()
    if not destino:
        raise correo_paciente.ErrorCorreo(f"{odontologo} no tiene correo de calendario.")
    inicio = (timezone.now() + timedelta(hours=1)).replace(second=0, microsecond=0)
    lineas = [
        "BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Palacios Iucci Dental Group//Agenda odontologos//ES",
        "METHOD:REQUEST", "BEGIN:VEVENT",
        f"UID:prueba-{odontologo.pk}-{int(inicio.timestamp())}@{settings.CORREO_USUARIO.rpartition('@')[2] or 'pidg'}",
        "SEQUENCE:0", f"DTSTAMP:{_utc(timezone.now())}", f"DTSTART:{_utc(inicio)}",
        f"DTEND:{_utc(inicio + timedelta(minutes=30))}",
        f"SUMMARY:{_escapar_ics('Prueba del programa del consultorio (puedes borrarla)')}",
        f'ORGANIZER;CN="{settings.CONSULTORIO_NOMBRE}":mailto:{settings.CORREO_USUARIO}',
        f"ATTENDEE;ROLE=REQ-PARTICIPANT;PARTSTAT=ACCEPTED;RSVP=FALSE:mailto:{destino}",
        "STATUS:CONFIRMED", "END:VEVENT", "END:VCALENDAR",
    ]
    datos = "\r\n".join(_doblar(x) for x in lineas) + "\r\n"
    m = EmailMultiAlternatives(
        subject="Prueba: tu agenda del consultorio en tu calendario",
        body=(f"Si en tu calendario aparece hoy a las {_hora(inicio)} un evento «Prueba del programa del "
              "consultorio», ya está todo listo: tus citas te llegarán solas. Puedes borrarlo.\n"),
        from_email=settings.DEFAULT_FROM_EMAIL, to=[destino])
    m.attach_alternative(datos, "text/calendar; charset=utf-8; method=REQUEST")
    m.attach("invite.ics", datos, "application/ics; method=REQUEST")
    try:
        m.send()
    except (smtplib.SMTPException, OSError) as e:
        raise correo_paciente.ErrorCorreo(correo_paciente._explicar(e))
