"""Horas en formato de 12 horas con a. m. / p. m., como se usan en el consultorio."""
from datetime import datetime

from django.utils import timezone
from django.utils.dateformat import format as formato_fecha


def _local(valor):
    if isinstance(valor, datetime) and timezone.is_aware(valor):
        return timezone.localtime(valor)
    return valor


def sufijo(valor):
    return "a. m." if _local(valor).hour < 12 else "p. m."


def hora_sin_sufijo(valor):
    v = _local(valor)
    return f"{v.hour % 12 or 12}:{v.minute:02d}"


def hora12(valor):
    """9:30 a. m. · 2:15 p. m. · 12:00 p. m. (mediodía)."""
    if valor in (None, ""):
        return ""
    return f"{hora_sin_sufijo(valor)} {sufijo(valor)}"


def fecha_hora(valor, formato="d/m/Y"):
    """Fecha con el formato de Django indicado + hora de 12 horas: 04/12/2026 9:30 a. m."""
    if valor in (None, ""):
        return ""
    return f"{formato_fecha(_local(valor), formato)} {hora12(valor)}"


def rango_horas(inicio, fin):
    """9:00–9:45 a. m. si ambas son de la mañana (o de la tarde); si no, 11:30 a. m.–12:15 p. m."""
    if sufijo(inicio) == sufijo(fin):
        return f"{hora_sin_sufijo(inicio)}–{hora12(fin)}"
    return f"{hora12(inicio)}–{hora12(fin)}"



