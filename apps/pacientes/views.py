"""Pacientes. MARCADOR: búsqueda, alta y edición se construyen en otra tarea.

Recepción y odontólogo entran aquí; los antecedentes médicos solo se
muestran si `request.user.es_odontologo` (ver `Paciente.CAMPOS_CLINICOS`).
"""

from django.shortcuts import get_object_or_404, render

from apps.cuentas.permisos import cualquier_rol

from .models import Paciente


@cualquier_rol
def lista(request):
    pacientes = Paciente.objects.filter(activo=True)[:50]
    return render(request, "pacientes/lista.html", {"pacientes": pacientes})


@cualquier_rol
def detalle(request, pk):
    paciente = get_object_or_404(Paciente, pk=pk)
    return render(request, "pacientes/detalle.html", {"paciente": paciente})
