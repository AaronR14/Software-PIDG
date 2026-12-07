"""Pacientes: lista con búsqueda y saldo, alta, edición y detalle.

Recepción y odontólogo entran aquí; los antecedentes médicos solo se
muestran y editan si el usuario es odontólogo (ver `Paciente.CAMPOS_CLINICOS`).
"""

from django.contrib import messages
from django.core.paginator import Paginator
import mimetypes

from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone

from apps.caja.models import Pago
from apps.clinica.models import Antecedentes
from apps.cuentas.models import registrar_acceso
from apps.cuentas.permisos import cualquier_rol

from .consultas import anotar_saldo, buscar
from .forms import PacienteForm
from .models import Paciente


def _ve_clinico(user):
    return user.is_superuser or user.es_odontologo


@cualquier_rol
def lista(request):
    q = request.GET.get("q", "").strip()
    con_deuda = request.GET.get("deuda") == "1"
    inactivos = request.GET.get("inactivos") == "1"

    pacientes = Paciente.objects.all() if inactivos else Paciente.objects.filter(activo=True)
    pacientes = anotar_saldo(buscar(pacientes, q))
    if con_deuda:
        pacientes = pacientes.filter(saldo_db__gt=0).order_by("-saldo_db", "apellidos", "nombres")

    pagina = Paginator(pacientes, 50).get_page(request.GET.get("pagina"))
    filtros = request.GET.copy()
    filtros.pop("pagina", None)
    return render(request, "pacientes/lista.html", {
        "pagina": pagina,
        "q": q,
        "con_deuda": con_deuda,
        "inactivos": inactivos,
        "filtros": filtros.urlencode(),
    })


@cualquier_rol
def nuevo(request):
    form = PacienteForm(request.POST or None, request.FILES or None, ver_clinico=_ve_clinico(request.user))
    if request.method == "POST" and form.is_valid():
        paciente = form.save(commit=False)
        paciente.creado_por = request.user
        paciente.save()
        messages.success(request, f"Paciente {paciente.nombre_completo} registrado.")
        return redirect("pacientes:detalle", paciente.pk)
    return render(request, "pacientes/form.html", {"form": form})


@cualquier_rol
def editar(request, pk):
    paciente = get_object_or_404(Paciente, pk=pk)
    form = PacienteForm(request.POST or None, request.FILES or None, instance=paciente, ver_clinico=_ve_clinico(request.user))
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Datos guardados.")
        return redirect("pacientes:detalle", paciente.pk)
    return render(request, "pacientes/form.html", {"form": form, "paciente": paciente})


@cualquier_rol
def detalle(request, pk):
    paciente = get_object_or_404(anotar_saldo(Paciente.objects.all()), pk=pk)
    ve_clinico = _ve_clinico(request.user)
    antecedentes = None
    if ve_clinico:
        registrar_acceso(request, paciente, "antecedentes")
        antecedentes = Antecedentes.vigentes_de(paciente)
    ahora = timezone.now()
    citas = paciente.citas.select_related("profesional")
    return render(request, "pacientes/detalle.html", {
        "paciente": paciente,
        "ve_clinico": ve_clinico,
        "antecedentes": antecedentes,
        "alertas": antecedentes.alertas() if antecedentes else [],
        "pestana": "paciente",
        "proximas": citas.filter(inicio__gte=ahora).order_by("inicio")[:10],
        "pasadas": citas.filter(inicio__lt=ahora).order_by("-inicio")[:10],
        "pagos": Pago.objects.vigentes().filter(paciente=paciente).order_by("-fecha")[:10],
        "planes": paciente.planes.select_related("profesional").prefetch_related("items", "firmas"),
        "controles": paciente.controles.select_related("cita", "profesional").order_by("-fecha")[:10],
    })


@cualquier_rol
def foto(request, pk):
    """La foto del paciente, solo para usuarios con sesión (nunca tiene URL pública)."""
    paciente = get_object_or_404(Paciente, pk=pk)
    if not paciente.foto:
        raise Http404
    try:
        fichero = paciente.foto.open("rb")
    except FileNotFoundError:
        raise Http404
    tipo = mimetypes.guess_type(paciente.foto.name)[0] or "application/octet-stream"
    respuesta = FileResponse(fichero, content_type=tipo)
    respuesta["Cache-Control"] = "private, max-age=3600"
    return respuesta
