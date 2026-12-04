"""Liquidación: de lo cobrado por cada odontólogo, cuánto queda para la clínica y cuánto le toca.

Los materiales de casa dental (comprados para un tratamiento y cobrados al
paciente) se descuentan de lo cobrado antes de repartir: clínica y odontólogo
se reparten el neto, cada material con el porcentaje del odontólogo al
registrarlo. Entran en el período por su fecha de compra.
"""

from datetime import datetime, time, timedelta
from decimal import ROUND_HALF_UP, Decimal

from django.utils import timezone

from .models import CENT, Pago

CERO = Decimal("0")


def pagos_del_periodo(desde, hasta):
    inicio = timezone.make_aware(datetime.combine(desde, time.min))
    fin = timezone.make_aware(datetime.combine(hasta + timedelta(days=1), time.min))
    return Pago.objects.vigentes().filter(fecha__gte=inicio, fecha__lt=fin).select_related(
        "paciente", "odontologo").order_by("fecha")


def materiales_del_periodo(desde, hasta):
    from apps.clinica.models import MaterialCasaDental

    return MaterialCasaDental.objects.vigentes().filter(
        fecha__gte=desde, fecha__lte=hasta, item__anulado=False,
    ).select_related("odontologo", "item__prestacion", "item__plan__paciente").order_by("fecha", "id")


def porcentaje_de(pago):
    """El porcentaje guardado al cobrar; si el pago es anterior a esta función, el actual del odontólogo."""
    if pago.porcentaje_clinica is not None:
        return pago.porcentaje_clinica
    return pago.odontologo.porcentaje_clinica if pago.odontologo_id else None


def partes(pago):
    pct = porcentaje_de(pago)
    if pct is None:
        return None, None, None
    clinica = (pago.monto * pct / 100).quantize(CENT, ROUND_HALF_UP)
    return pct, clinica, pago.monto - clinica


def partes_material(material):
    """(pct, lo que asume la clínica, lo que asume el odontólogo) de un material de casa dental."""
    pct = material.porcentaje_clinica
    if pct is None:
        pct = material.odontologo.porcentaje_clinica
    clinica = (material.monto * pct / 100).quantize(CENT, ROUND_HALF_UP)
    return pct, clinica, material.monto - clinica


CAMPOS = ("cobrado", "casa_dental", "neto", "clinica", "odontologo_parte")


def liquidar(pagos, materiales=()):
    filas = {}
    sin_asignar = {"n": 0, "cobrado": CERO}

    def fila(odontologo):
        return filas.setdefault(odontologo.pk, {
            "odontologo": odontologo, "n": 0, "n_materiales": 0, "porcentajes": set(),
            **{k: CERO for k in CAMPOS},
        })

    for p in pagos:
        if not p.odontologo_id:
            sin_asignar["n"] += 1
            sin_asignar["cobrado"] += p.monto
            continue
        pct, clinica, odo = partes(p)
        f = fila(p.odontologo)
        f["n"] += 1
        f["cobrado"] += p.monto
        f["clinica"] += clinica
        f["odontologo_parte"] += odo
        f["porcentajes"].add(pct)
    for m in materiales:
        pct, clinica, odo = partes_material(m)
        f = fila(m.odontologo)
        f["n_materiales"] += 1
        f["casa_dental"] += m.monto
        f["clinica"] -= clinica
        f["odontologo_parte"] -= odo
        f["porcentajes"].add(pct)
    lista = sorted(filas.values(), key=lambda f: str(f["odontologo"]).lower())
    for f in lista:
        f["porcentajes"] = sorted(f["porcentajes"])
        f["neto"] = f["cobrado"] - f["casa_dental"]
    total = {k: sum((f[k] for f in lista), CERO) for k in CAMPOS}
    total["n"] = sum(f["n"] for f in lista)
    total["n_materiales"] = sum(f["n_materiales"] for f in lista)
    return lista, sin_asignar, total
