"""Guardar una firma, venga de la pantalla de la PC o del teléfono."""

from django.db import transaction

from apps.clinica.models import EstadoPlan

from . import imagen
from .documentos import texto_de
from .models import Firma, TipoDocumento


def _ip(request):
    return request.META.get("REMOTE_ADDR") or None


@transaction.atomic
def registrar(request, tipo, obj, datos, recogida_por, medio):
    png = imagen.procesar(datos["trazo"])
    firma = Firma(
        paciente=obj.paciente, tipo=tipo, imagen=png, firmante=datos["firmante"].strip(),
        calidad=datos["calidad"], cedula_firmante=(datos.get("cedula_firmante") or "").strip(),
        recogida_por=recogida_por, medio=medio, ip=_ip(request),
        dispositivo=(request.META.get("HTTP_USER_AGENT") or "")[:250],
        documento=texto_de(tipo, obj), creado_por=recogida_por,
    )
    setattr(firma, tipo, obj)
    firma.save()
    # Firmar el presupuesto es aceptarlo.
    if tipo == TipoDocumento.PLAN and obj.estado in (EstadoPlan.BORRADOR, EstadoPlan.PRESENTADO, EstadoPlan.NO_ACEPTADO):
        obj.cambiar_estado(EstadoPlan.ACEPTADO)
    return firma
