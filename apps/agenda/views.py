"""Agenda. MARCADOR: la vista semanal con estados y recordatorio se construye en otra tarea."""

from datetime import timedelta

from django.shortcuts import render
from django.utils import timezone

from apps.cuentas.permisos import cualquier_rol

from .models import Cita


@cualquier_rol
def semana(request):
    hoy = timezone.localdate()
    lunes = hoy - timedelta(days=hoy.weekday())
    citas = Cita.objects.filter(inicio__date__gte=lunes, inicio__date__lt=lunes + timedelta(days=7)).select_related("paciente")
    return render(request, "agenda/semana.html", {"lunes": lunes, "citas": citas})
