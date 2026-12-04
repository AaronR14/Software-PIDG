"""Ficha clínica. Solo odontólogo. MARCADOR: odontograma, planes y evoluciones vienen después."""

from django.shortcuts import get_object_or_404, render

from apps.cuentas.models import registrar_acceso
from apps.cuentas.permisos import solo_odontologo
from apps.pacientes.models import Paciente


@solo_odontologo
def ficha(request, pk):
    paciente = get_object_or_404(Paciente, pk=pk)
    registrar_acceso(request, paciente, "ficha clínica")
    return render(request, "clinica/ficha.html", {
        "paciente": paciente,
        "planes": paciente.planes.all(),
        "evoluciones": paciente.evoluciones.vigentes()[:20],
        "odontograma": paciente.odontograma.vigentes(),
    })
