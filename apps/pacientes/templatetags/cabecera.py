"""Cabecera del paciente: tarjeta con foto, nombre, contacto y datos clave, y sus pestañas.

Se usa igual en la pantalla del paciente, en todas las pestañas de la ficha
clínica y en el estado de cuenta, para que siempre se vea a quién se atiende.
La alerta médica solo sale si la vista la pasó en `alertas` (las vistas que
la pasan ya comprobaron que el usuario es odontólogo).
"""

from django import template
from django.utils import timezone

from apps.agenda.models import EstadoCita
from apps.agenda.whatsapp import normalizar_telefono

register = template.Library()

NO_CUENTAN = (EstadoCita.CANCELADA, EstadoCita.NO_ASISTIO)


def odontologo_tratante(paciente, ultima, proxima):
    """Quien lo atendió en su última cita; si no, quien lo verá en la próxima; si no, el de su plan más reciente."""
    for cita in (ultima, proxima):
        if cita and cita.profesional_id:
            return cita.profesional
    plan = paciente.planes.filter(profesional__isnull=False).select_related("profesional").order_by("-creado_en").first()
    return plan.profesional if plan else None


def _saldo(paciente):
    saldo = getattr(paciente, "saldo_db", None)
    if saldo is None:
        from apps.pacientes.consultas import anotar_saldo
        from apps.pacientes.models import Paciente

        saldo = anotar_saldo(Paciente.objects.filter(pk=paciente.pk)).values_list("saldo_db", flat=True).first()
    return saldo


@register.inclusion_tag("pacientes/_cabecera.html", takes_context=True)
def cabecera_paciente(context, paciente):
    request = context.get("request")
    usuario = getattr(request, "user", None)
    ve_clinico = bool(usuario and (usuario.is_superuser or getattr(usuario, "es_odontologo", False)))
    ahora = timezone.now()
    citas = paciente.citas.exclude(estado__in=NO_CUENTAN).select_related("profesional")
    ultima = citas.filter(inicio__lt=ahora).order_by("-inicio").first()
    proxima = citas.filter(inicio__gte=ahora).order_by("inicio").first()
    numero = normalizar_telefono(paciente.telefono)
    return {
        "request": request,
        "paciente": paciente,
        "pestana": context.get("pestana", ""),
        "ve_clinico": ve_clinico,
        "alertas": context.get("alertas") or [],
        "ultima": ultima,
        "proxima": proxima,
        "tratante": odontologo_tratante(paciente, ultima, proxima),
        "saldo": _saldo(paciente),
        "tel": f"+{numero}" if numero else "",
        "whatsapp": f"https://wa.me/{numero}" if numero else "",
        "CONSULTORIO_MONEDA": context.get("CONSULTORIO_MONEDA", ""),
    }
