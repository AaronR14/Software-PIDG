"""Liquidación: de lo cobrado por cada odontólogo, cuánto queda para la clínica y cuánto le toca."""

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


def liquidar(pagos):
    filas = {}
    sin_asignar = {"n": 0, "cobrado": CERO}
    for p in pagos:
        if not p.odontologo_id:
            sin_asignar["n"] += 1
            sin_asignar["cobrado"] += p.monto
            continue
        pct, clinica, odo = partes(p)
        f = filas.setdefault(p.odontologo_id, {
            "odontologo": p.odontologo, "n": 0, "cobrado": CERO, "clinica": CERO, "odontologo_parte": CERO,
            "porcentajes": set(),
        })
        f["n"] += 1
        f["cobrado"] += p.monto
        f["clinica"] += clinica
        f["odontologo_parte"] += odo
        f["porcentajes"].add(pct)
    lista = sorted(filas.values(), key=lambda f: str(f["odontologo"]).lower())
    for f in lista:
        f["porcentajes"] = sorted(f["porcentajes"])
    total = {k: sum((f[k] for f in lista), CERO) for k in ("cobrado", "clinica", "odontologo_parte")}
    total["n"] = sum(f["n"] for f in lista)
    return lista, sin_asignar, total
