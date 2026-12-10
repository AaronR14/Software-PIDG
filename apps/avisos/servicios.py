"""Avisos automáticos con reglas fijas: sin IA, sin costo y sin enviar datos a nadie más.

1. Recordatorio de cita al paciente, por correo, el día antes.
   - Solo citas agendadas o confirmadas con la casilla «Enviar la cita por
     correo al paciente» y si el paciente tiene correo en su ficha.
   - Sale desde la hora fijada (7 a. m. por defecto) del día anterior. Si
     mañana es domingo, el sábado también se recuerdan las del lunes.
   - No se recuerda una cita cuyo correo se envió hoy (se agendó o se movió
     hoy mismo: el paciente ya la tiene fresca).
   - Si la cita se mueve después, se recuerda otra vez para la nueva hora.
   - Lleva lo mismo que el correo de la cita: fecha, hora, odontólogo y datos
     del consultorio. Nunca el motivo ni datos clínicos.

2. Lista de controles de hoy por correo al consultorio cada mañana: a quién
   le toca hoy y quiénes siguen atrasados, con teléfono. La llamada la hace
   siempre una persona.

Quién lo dispara: un reloj dentro del mismo programa (ver `reloj.py`), sin
cron ni servicio extra. Si se prefiere un cron, `python manage.py enviar_avisos`
hace lo mismo. Varias copias del programa a la vez no duplican nada: cada
envío se «aparta» primero en la base de datos.
"""

import logging
import smtplib
from datetime import datetime, time, timedelta

from django.conf import settings
from django.core.mail import EmailMultiAlternatives
from django.db import IntegrityError, transaction
from django.db.models import F, Q
from django.template.loader import render_to_string
from django.utils import timezone
from django.utils.formats import date_format

from apps.agenda import correo
from apps.agenda.models import Cita, EstadoCita
from apps.controles.models import Control

from .models import AvisoDiario, ConfigAvisos, TipoAviso

log = logging.getLogger(__name__)

# Atrasados que se listan en el correo de controles (el resto, en el programa).
MAX_ATRASADOS = 40


# ------------------------------------------------------------ recordatorio de cita


def dias_a_recordar(hoy):
    """Mañana; y si mañana es domingo, también el lunes."""
    manana = hoy + timedelta(days=1)
    dias = [manana]
    if manana.weekday() == 6:
        dias.append(manana + timedelta(days=1))
    return dias


def citas_por_recordar(hoy=None):
    hoy = hoy or timezone.localdate()
    dias = dias_a_recordar(hoy)
    desde, hasta = _rango(dias)
    hoy_inicio, _ = _rango([hoy])
    return (Cita.objects.filter(inicio__gte=desde, inicio__lt=hasta, estado__in=correo.ACTIVAS, enviar_correo=True,
                                paciente__activo=True)
            .exclude(paciente__email="")
            .exclude(recordatorio_correo_para=F("inicio"))
            .exclude(correo_enviado_en__gte=hoy_inicio)
            .select_related("paciente", "profesional")
            .order_by("inicio"))


def _rango(dias):
    zona = timezone.get_current_timezone()
    inicio = time.min
    return (timezone.make_aware(datetime.combine(dias[0], inicio), zona),
            timezone.make_aware(datetime.combine(dias[-1] + timedelta(days=1), inicio), zona))


def resumen_recordatorios(hoy=None):
    """Para el menú Correo: de las citas que tocan recordar hoy, cuántas ya salieron y cuántas faltan."""
    hoy = hoy or timezone.localdate()
    desde, hasta = _rango(dias_a_recordar(hoy))
    return {
        "dias": dias_a_recordar(hoy),
        "enviados": Cita.objects.filter(inicio__gte=desde, inicio__lt=hasta, recordatorio_correo_para=F("inicio"),
                                        recordatorio_correo_error="").count(),
        "pendientes": citas_por_recordar(hoy).count(),
    }


def citas_de_manana(hoy=None):
    """Citas activas de los días que toca recordar hoy (para la lista «Recordar citas»)."""
    hoy = hoy or timezone.localdate()
    desde, hasta = _rango(dias_a_recordar(hoy))
    return (Cita.objects.filter(inicio__gte=desde, inicio__lt=hasta, estado__in=correo.ACTIVAS)
            .select_related("paciente", "profesional").order_by("inicio", "profesional__first_name"))


def sin_recordar(hoy=None):
    """Las que nadie ha recordado: ni WhatsApp, ni correo automático, ni están confirmadas."""
    return (citas_de_manana(hoy).filter(recordatorio_enviado_en__isnull=True)
            .exclude(estado=EstadoCita.CONFIRMADA)
            .exclude(Q(recordatorio_correo_para=F("inicio")) & Q(recordatorio_correo_error="")))


def _apartar(cita):
    """Marca la cita como recordada antes de enviar: si otra copia del programa ya lo hizo, no se envía."""
    return (Cita.objects.filter(pk=cita.pk)
            .filter(Q(recordatorio_correo_para__isnull=True) | ~Q(recordatorio_correo_para=F("inicio")))
            .update(recordatorio_correo_para=cita.inicio, recordatorio_correo_error="")) == 1


def recordar(cita):
    """Envía el recordatorio de una cita. Devuelve True si salió."""
    if not _apartar(cita):
        return False
    try:
        correo.mensaje(cita, correo.RECORDATORIO).send()
    except smtplib.SMTPRecipientsRefused as e:
        # La dirección está mal: no se reintenta (queda el error a la vista en el menú Correo).
        Cita.objects.filter(pk=cita.pk).update(recordatorio_correo_error=correo._explicar(e)[:300])
        return False
    except (smtplib.SMTPException, OSError) as e:
        # Sin internet o clave mal puesta: se suelta para reintentar en la próxima vuelta.
        log.warning("Recordatorio de la cita %s: %s", cita.pk, e)
        Cita.objects.filter(pk=cita.pk).update(recordatorio_correo_para=None,
                                               recordatorio_correo_error=correo._explicar(e)[:300])
        return False
    return True


def enviar_recordatorios(hoy=None):
    """Devuelve (enviados, fallidos)."""
    enviados = fallidos = 0
    for cita in citas_por_recordar(hoy):
        if recordar(cita):
            enviados += 1
        elif Cita.objects.filter(pk=cita.pk).exclude(recordatorio_correo_error="").exists():
            fallidos += 1
    return enviados, fallidos


# ------------------------------------------------------------ controles del día


def controles_del_dia(hoy=None):
    """(los de hoy, los atrasados): controles por contactar a quienes ya les toca."""
    hoy = hoy or timezone.localdate()
    qs = (Control.objects.vencidos(hoy).con_fecha_efectiva()
          .select_related("paciente", "profesional").order_by("fecha_efectiva", "paciente__apellidos"))
    de_hoy = [c for c in qs.filter(fecha_efectiva=hoy)]
    atrasados = qs.filter(fecha_efectiva__lt=hoy)
    return de_hoy, atrasados


def mensaje_controles(hoy, de_hoy, atrasados, destinos):
    n_atrasados = atrasados.count()
    ctx = {
        "fecha": date_format(hoy, r"l j \d\e F").capitalize(),
        "de_hoy": de_hoy,
        "atrasados": list(atrasados[:MAX_ATRASADOS]),
        "n_atrasados": n_atrasados,
        "faltan": max(0, n_atrasados - MAX_ATRASADOS),
        "consultorio": settings.CONSULTORIO_NOMBRE,
        "enlace": _enlace_lista(),
    }
    partes = []
    if de_hoy:
        partes.append(f"{len(de_hoy)} hoy")
    if n_atrasados:
        partes.append(f"{n_atrasados} atrasado{'s' if n_atrasados != 1 else ''}")
    m = EmailMultiAlternatives(
        subject=f"Controles por llamar · {ctx['fecha']}: {', '.join(partes) or 'ninguno'}",
        body=render_to_string("avisos/correo/controles.txt", ctx),
        from_email=settings.DEFAULT_FROM_EMAIL,
        to=destinos,
    )
    m.attach_alternative(render_to_string("avisos/correo/controles.html", ctx), "text/html")
    return m


def _apartar_aviso(hoy, forzar):
    """Aparta el aviso de hoy para que salga una sola vez aunque haya varias copias del programa."""
    try:
        with transaction.atomic():
            return AvisoDiario.objects.create(tipo=TipoAviso.CONTROLES, fecha=hoy, error="enviando")
    except IntegrityError:
        pass
    aviso = AvisoDiario.objects.get(tipo=TipoAviso.CONTROLES, fecha=hoy)
    if forzar:
        return aviso
    # Solo se reintenta uno que falló (con error y sin enviar), y solo una copia lo aparta.
    apartado = (AvisoDiario.objects.filter(pk=aviso.pk, enviado_en__isnull=True)
                .exclude(error__in=["", "enviando"]).update(error="enviando"))
    return aviso if apartado else None


def _enlace_lista():
    from . import reloj

    base = (settings.CONSULTORIO_URL_FIRMAS or reloj.direccion_programa).rstrip("/")
    return f"{base}/controles/?periodo=vencidos" if base else ""


def enviar_controles(hoy=None, forzar=False):
    """Envía la lista una vez al día. Devuelve el AvisoDiario o None si no tocaba.

    Con `forzar` (botón «Enviar ahora») se envía aunque ya haya salido hoy.
    """
    hoy = hoy or timezone.localdate()
    config = ConfigAvisos.actual()
    destinos = config.destinos_controles
    if not destinos:
        return None
    de_hoy, atrasados = controles_del_dia(hoy)
    if not de_hoy and not atrasados.exists() and not forzar:
        return None
    aviso = _apartar_aviso(hoy, forzar)
    if aviso is None:
        return None
    aviso.destino = ", ".join(destinos)[:300]
    aviso.cantidad = len(de_hoy) + atrasados.count()
    try:
        mensaje_controles(hoy, de_hoy, atrasados, destinos).send()
    except (smtplib.SMTPException, OSError) as e:
        # Queda el error a la vista y se reintenta en la próxima vuelta.
        log.warning("Aviso de controles: %s", e)
        aviso.error = correo._explicar(e)[:300]
        aviso.save()
        raise
    aviso.enviado_en = timezone.now()
    aviso.error = ""
    aviso.save()
    return aviso


# ------------------------------------------------------------ todo junto


def es_hora(config=None, ahora=None):
    config = config or ConfigAvisos.actual()
    ahora = timezone.localtime(ahora)
    return ahora.hour >= config.hora


def revisar(ahora=None):
    """Lo que hace el reloj cada pocos minutos. Nunca lanza excepciones."""
    if not correo.configurado():
        return {}
    config = ConfigAvisos.actual()
    if not es_hora(config, ahora):
        return {}
    hoy = timezone.localtime(ahora).date()
    resultado = {}
    if config.recordar_citas:
        try:
            resultado["recordatorios"] = enviar_recordatorios(hoy)
        except Exception:
            log.exception("Avisos: error inesperado en los recordatorios")
    try:
        resultado["controles"] = enviar_controles(hoy)
    except (smtplib.SMTPException, OSError):
        pass
    except Exception:
        log.exception("Avisos: error inesperado en la lista de controles")
    return resultado
