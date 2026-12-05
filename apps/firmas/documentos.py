"""Los tres tipos de documento que se firman, vistos de forma uniforme.

`texto_de` arma el texto exacto que el paciente ve al firmar. Ese texto se
guarda en la firma y su huella SHA-256 permite saber después si el documento
cambió (por ejemplo, si se agregaron tratamientos al plan ya firmado).
"""

from django.conf import settings
from django.core.exceptions import PermissionDenied
from django.shortcuts import get_object_or_404
from django.urls import reverse
from django.utils import timezone

from apps.clinica.models import Evolucion, PlanTratamiento
from apps.cuentas.models import Rol

from .models import Consentimiento, TipoDocumento


def _dinero(valor):
    texto = f"{valor:,.2f}".replace(",", "_").replace(".", ",").replace("_", ".")
    return f"{texto} {settings.CONSULTORIO_MONEDA}"


def _cabecera(titulo, paciente, profesional, fecha):
    return [
        settings.CONSULTORIO_NOMBRE,
        titulo,
        f"Paciente: {paciente.nombre_completo} · Cédula: {paciente.cedula or 'sin cédula'}",
        f"Odontólogo: {profesional or '—'}",
        f"Fecha: {fecha:%d/%m/%Y}",
        "",
    ]


def _donde(item):
    if not item.diente:
        return "boca completa"
    return f"diente {item.diente}" + (f" ({item.caras})" if item.caras else "")


def texto_de(tipo, obj):
    if tipo == TipoDocumento.CONSENTIMIENTO:
        titulo = f"Consentimiento informado N.º {obj.pk}: {obj.titulo}" + (f" · {obj.detalle}" if obj.detalle else "")
        lineas = _cabecera(titulo, obj.paciente, obj.profesional, obj.fecha) + [obj.texto.strip()]
    elif tipo == TipoDocumento.PLAN:
        lineas = _cabecera(f"Plan de tratamiento N.º {obj.pk}: {obj.nombre}", obj.paciente, obj.profesional,
                           timezone.localtime(obj.creado_en))
        lineas.append("Tratamientos:")
        for fase, items, subtotal in obj.fases(obj.items_vigentes().select_related("prestacion").order_by("fase", "orden", "id")):
            lineas.append(f"Fase {fase}")
            for i in items:
                cant = f" × {i.cantidad}" if i.cantidad != 1 else ""
                lineas.append(f"- {i.prestacion.nombre}, {_donde(i)}{cant}: {_dinero(i.total)}")
        if obj.descuento_total:
            lineas.append(f"Descuento general: -{_dinero(obj.descuento_total)}")
        lineas += [f"Total: {_dinero(obj.total)}", "",
                   "Acepto el plan de tratamiento y el presupuesto descritos. Entiendo que el plan puede cambiar "
                   "si durante el tratamiento aparecen hallazgos nuevos, y que cualquier cambio se me informará."]
    elif tipo == TipoDocumento.EVOLUCION:
        lineas = _cabecera("Constancia de tratamiento realizado", obj.paciente, obj.profesional,
                           timezone.localtime(obj.fecha))
        hechos = list(obj.items_realizados.select_related("prestacion").order_by("id"))
        if hechos:
            lineas.append("Tratamientos realizados en esta sesión:")
            lineas += [f"- {i.prestacion.nombre}, {_donde(i)}" for i in hechos]
            lineas.append("")
        lineas += ["Detalle de la sesión:", obj.texto.strip(), "",
                   "Declaro que recibí el tratamiento descrito en esta sesión."]
    else:
        raise ValueError(tipo)
    return "\n".join(lineas)


def titulo_de(tipo, obj):
    if tipo == TipoDocumento.CONSENTIMIENTO:
        return f"Consentimiento: {obj.titulo}" + (f" ({obj.detalle})" if obj.detalle else "")
    if tipo == TipoDocumento.PLAN:
        return f"Plan de tratamiento: {obj.nombre}"
    return f"Tratamiento realizado el {timezone.localtime(obj.fecha):%d/%m/%Y}"


def obtener(tipo, objeto_id, paciente_id=None):
    modelos = {
        TipoDocumento.CONSENTIMIENTO: Consentimiento.objects.select_related("paciente", "profesional"),
        TipoDocumento.PLAN: PlanTratamiento.objects.select_related("paciente", "profesional"),
        TipoDocumento.EVOLUCION: Evolucion.objects.select_related("paciente", "profesional"),
    }
    if tipo not in modelos:
        raise PermissionDenied
    filtro = {"pk": objeto_id}
    if paciente_id is not None:
        filtro["paciente_id"] = paciente_id
    return get_object_or_404(modelos[tipo], **filtro)


def puede_firmar(usuario, tipo):
    """Recepción puede recoger la firma del presupuesto aceptado; lo clínico, solo odontólogos."""
    if usuario.is_superuser or usuario.rol == Rol.ODONTOLOGO:
        return True
    return tipo == TipoDocumento.PLAN and usuario.rol == Rol.RECEPCION


def url_volver(tipo, obj, usuario=None):
    if tipo == TipoDocumento.CONSENTIMIENTO:
        return reverse("firmas:consentimiento", args=[obj.paciente_id, obj.pk])
    if tipo == TipoDocumento.PLAN:
        if usuario is not None and not (usuario.is_superuser or usuario.rol == Rol.ODONTOLOGO):
            return reverse("pacientes:detalle", args=[obj.paciente_id])
        return reverse("clinica:plan", args=[obj.paciente_id, obj.pk])
    return reverse("clinica:evoluciones", args=[obj.paciente_id]) + f"#evolucion-{obj.pk}"


def firma_vigente(tipo, obj):
    return obj.firmas.vigentes().select_related("recogida_por").first()
