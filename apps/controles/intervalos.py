"""Cada cuánto toca un control: una cantidad y una unidad (días, semanas, meses o años)."""

import calendar
import re
import unicodedata
from datetime import date, timedelta

from django.db import models


class Unidad(models.TextChoices):
    DIAS = "dias", "días"
    SEMANAS = "semanas", "semanas"
    MESES = "meses", "meses"
    ANIOS = "anios", "años"


SINGULAR = {Unidad.DIAS: "día", Unidad.SEMANAS: "semana", Unidad.MESES: "mes", Unidad.ANIOS: "año"}


def sumar_meses(dia, meses):
    """Misma fecha `meses` después; si el día no existe (31 → 30/28), el último del mes."""
    total = dia.month - 1 + meses
    anio, mes = dia.year + total // 12, total % 12 + 1
    return date(anio, mes, min(dia.day, calendar.monthrange(anio, mes)[1]))


def sumar(dia, cantidad, unidad):
    if unidad == Unidad.DIAS:
        return dia + timedelta(days=cantidad)
    if unidad == Unidad.SEMANAS:
        return dia + timedelta(weeks=cantidad)
    if unidad == Unidad.ANIOS:
        return sumar_meses(dia, 12 * cantidad)
    return sumar_meses(dia, cantidad)


def texto(cantidad, unidad):
    """«1 semana», «15 días», «6 meses», «1 año»; "" si no hay control."""
    if not cantidad:
        return ""
    nombre = SINGULAR.get(unidad, "mes") if cantidad == 1 else Unidad(unidad).label
    return f"{cantidad} {nombre}"


def _sin_tildes(t):
    return "".join(c for c in unicodedata.normalize("NFD", t.lower()) if unicodedata.category(c) != "Mn")


def leer(valor):
    """«6 meses», «15 dias», «2 semanas», «1 año» o «6» (meses) → (cantidad, unidad); (None, meses) si vacío.

    Lanza ValueError si no se entiende.
    """
    t = _sin_tildes((valor or "").strip())
    if not t:
        return None, Unidad.MESES
    m = re.fullmatch(r"(\d+)\s*([a-z]*)", t)
    if not m:
        raise ValueError(valor)
    cantidad, palabra = int(m.group(1)), m.group(2)
    for unidad, prefijos in ((Unidad.DIAS, ("d",)), (Unidad.SEMANAS, ("s",)), (Unidad.MESES, ("m", "")),
                             (Unidad.ANIOS, ("a",))):
        if any(palabra.startswith(p) if p else palabra == "" for p in prefijos):
            return cantidad, unidad
    raise ValueError(valor)
