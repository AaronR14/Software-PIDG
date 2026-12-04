"""Caja del día. MARCADOR: registro de pagos y deudas se construye en otra tarea."""

from django.db.models import Sum
from django.shortcuts import render
from django.utils import timezone

from apps.cuentas.permisos import cualquier_rol

from .models import Pago


@cualquier_rol
def dia(request):
    hoy = timezone.localdate()
    pagos = Pago.objects.vigentes().filter(fecha__date=hoy).select_related("paciente")
    por_medio = pagos.values("medio").annotate(total=Sum("monto")).order_by("medio")
    return render(request, "caja/dia.html", {"hoy": hoy, "pagos": pagos, "por_medio": por_medio})
