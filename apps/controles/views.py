"""Lista de controles (recall): a quién toca llamar, registrar la llamada y agendar la cita.

Recepción y odontólogos la usan. El contacto lo hace siempre una persona:
el programa no envía mensajes solo.
"""

from datetime import timedelta
from urllib.parse import urlencode

from django.contrib import messages
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Count, Prefetch, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from apps.agenda.forms import odontologos
from apps.agenda.models import Cita, EstadoCita
from apps.cuentas.permisos import cualquier_rol
from apps.pacientes.models import Paciente

from .forms import ContactoForm, ControlForm
from .models import ABIERTOS, ContactoControl, Control, EstadoControl, ResultadoContacto

PESTANAS = [("por_contactar", "Por contactar"), ("agendados", "Agendados"), ("cerrados", "Hechos y descartados")]
PERIODOS = [("todos", "Todos (los que ya les toca primero)"), ("vencidos", "Solo los que ya les toca"),
            ("30", "Les toca en los próximos 30 días"), ("90", "Próximos 90 días")]


def _volver(request, defecto=None):
    siguiente = request.POST.get("siguiente") or request.GET.get("siguiente") or ""
    if siguiente.startswith("/") and not siguiente.startswith("//"):
        return siguiente
    return defecto or reverse("controles:lista")


def _proximas_citas(pacientes_ids):
    """Primera cita futura (no cancelada) de cada paciente: puede que ya esté agendado por otro lado."""
    citas = (Cita.objects.filter(paciente_id__in=pacientes_ids, inicio__gte=timezone.now())
             .exclude(estado__in=[EstadoCita.CANCELADA, EstadoCita.NO_ASISTIO])
             .select_related("profesional").order_by("-inicio"))
    return {c.paciente_id: c for c in citas}  # al ir de la última a la primera, queda la más próxima


@cualquier_rol
def lista(request):
    hoy = timezone.localdate()
    ver = request.GET.get("ver") if request.GET.get("ver") in dict(PESTANAS) else "por_contactar"
    periodo = request.GET.get("periodo") if request.GET.get("periodo") in dict(PERIODOS) else "todos"
    q = request.GET.get("q", "").strip()
    sin_contactar = request.GET.get("sin_contactar") == "1"
    prof = request.GET.get("profesional", "")
    profesional = odontologos().filter(pk=prof).first() if prof.isdigit() else None

    base = Control.objects.con_fecha_efectiva().filter(paciente__activo=True)
    if profesional:
        base = base.filter(profesional=profesional)
    if q:
        for palabra in q.split():
            base = base.filter(Q(paciente__nombres__icontains=palabra) | Q(paciente__apellidos__icontains=palabra)
                               | Q(paciente__cedula__icontains=palabra) | Q(paciente__telefono__icontains=palabra)
                               | Q(motivo__icontains=palabra))

    por_contactar = base.filter(estado=EstadoControl.PENDIENTE)
    if periodo == "vencidos":
        por_contactar = por_contactar.filter(fecha_efectiva__lte=hoy)
    elif periodo in ("30", "90"):
        por_contactar = por_contactar.filter(fecha_efectiva__lte=hoy + timedelta(days=int(periodo)))
    conteos = {
        "por_contactar": por_contactar.count(),
        "agendados": base.filter(estado=EstadoControl.AGENDADO).count(),
    }
    if ver == "por_contactar":
        qs = por_contactar.annotate(n_contactos=Count("contactos"))
        if sin_contactar:
            qs = qs.filter(n_contactos=0)
        qs = qs.order_by("fecha_efectiva", "paciente__apellidos")
    elif ver == "agendados":
        qs = base.filter(estado=EstadoControl.AGENDADO).order_by("cita__inicio")
    else:
        qs = base.exclude(estado__in=ABIERTOS).order_by("-cerrado_en")

    qs = qs.select_related("paciente", "profesional", "cita", "cita__profesional", "cerrado_por").prefetch_related(
        Prefetch("contactos", queryset=ContactoControl.objects.select_related("creado_por")))
    pagina = Paginator(qs, 50).get_page(request.GET.get("pagina"))
    citas = _proximas_citas([c.paciente_id for c in pagina]) if ver == "por_contactar" else {}
    for c in pagina:
        c.cita_futura = citas.get(c.paciente_id)
        c.ultimo = next(iter(c.contactos.all()), None)

    filtros = {"ver": ver, "periodo": periodo, "q": q, "profesional": prof}
    if sin_contactar:
        filtros["sin_contactar"] = "1"
    return render(request, "controles/lista.html", {
        "pagina": pagina, "ver": ver, "periodo": periodo, "q": q, "sin_contactar": sin_contactar,
        "profesional": profesional, "odontologos": odontologos(), "pestanas": PESTANAS, "periodos": PERIODOS,
        "conteos": conteos, "hoy": hoy, "filtros": urlencode(filtros),
        "volver": request.get_full_path(), "contacto_form": ContactoForm(),
        "filtros_sin_ver": urlencode({k: v for k, v in filtros.items() if k != "ver"}),
    })


@cualquier_rol
def nuevo(request):
    paciente = None
    if request.GET.get("paciente", "").isdigit():
        paciente = get_object_or_404(Paciente, pk=request.GET["paciente"])
    inicial = {"profesional": request.user if request.user.es_odontologo else None}
    form = ControlForm(request.POST or None, paciente=paciente, initial=inicial)
    if request.method == "POST" and form.is_valid():
        control = form.save(commit=False)
        control.creado_por = request.user
        control.save()
        messages.success(request, f"Control de {control.paciente.nombre_completo} para el {control.fecha:%d/%m/%Y}.")
        return redirect(_volver(request, reverse("pacientes:detalle", args=[control.paciente_id])))
    return render(request, "controles/form.html", {"form": form, "paciente": paciente,
                                                   "volver": _volver(request)})


@cualquier_rol
def detalle(request, pk):
    control = get_object_or_404(Control.objects.select_related("paciente", "cita", "evolucion"), pk=pk)
    form = ControlForm(request.POST or None, instance=control)
    if request.method == "POST" and control.abierto and form.is_valid():
        form.save()
        messages.success(request, "Control actualizado.")
        return redirect(_volver(request))
    return render(request, "controles/detalle.html", {
        "control": control, "form": form, "contacto_form": ContactoForm(),
        "contactos": control.contactos.select_related("creado_por"),
        "cita_futura": _proximas_citas([control.paciente_id]).get(control.paciente_id),
        "volver": _volver(request),
    })


@require_POST
@cualquier_rol
def contacto(request, pk):
    control = get_object_or_404(Control.objects.select_related("paciente"), pk=pk)
    form = ContactoForm(request.POST)
    if not control.abierto:
        messages.error(request, "Ese control ya está cerrado.")
    elif not form.is_valid():
        errores = "; ".join(e for lista in form.errors.values() for e in lista)
        messages.error(request, f"No se guardó la llamada: {errores}")
    else:
        with transaction.atomic():
            c = form.save(commit=False)
            c.control, c.creado_por = control, request.user
            c.save()
            resultado = c.resultado
            if resultado == ResultadoContacto.NO_DESEA:
                control.cerrar(EstadoControl.DESCARTADO, request.user, f"No desea el control. {c.nota}".strip())
            elif form.cleaned_data.get("proximo_contacto"):
                control.proximo_contacto = form.cleaned_data["proximo_contacto"]
                control.save(update_fields=["proximo_contacto"])
        texto = f"{control.paciente.nombre_completo}: {c.get_resultado_display().lower()}."
        if control.estado == EstadoControl.DESCARTADO:
            texto += " Se quitó de la lista."
        elif control.proximo_contacto and control.proximo_contacto > timezone.localdate():
            texto += f" Vuelve a la lista el {control.proximo_contacto:%d/%m/%Y}."
        messages.success(request, texto)
    return redirect(_volver(request))


@require_POST
@cualquier_rol
def descartar(request, pk):
    control = get_object_or_404(Control.objects.select_related("paciente"), pk=pk)
    motivo = request.POST.get("motivo", "").strip()
    if not control.abierto:
        messages.error(request, "Ese control ya está cerrado.")
    elif not motivo:
        messages.error(request, "Indica por qué se descarta el control.")
    else:
        control.cerrar(EstadoControl.DESCARTADO, request.user, motivo)
        messages.success(request, f"Control de {control.paciente.nombre_completo} descartado.")
    return redirect(_volver(request))


@require_POST
@cualquier_rol
def reabrir(request, pk):
    control = get_object_or_404(Control, pk=pk)
    if not control.abierto:
        control.estado = EstadoControl.PENDIENTE
        control.cerrado_en = control.cerrado_por = None
        control.motivo_cierre = ""
        control.cita = None
        control.save()
        messages.success(request, "Control abierto de nuevo: vuelve a la lista por contactar.")
    return redirect(_volver(request))


@require_POST
@cualquier_rol
def vincular(request, pk):
    """El paciente ya tenía (o sacó) una cita por otro lado: esa cita cumple el control."""
    control = get_object_or_404(Control.objects.select_related("paciente"), pk=pk)
    cita = get_object_or_404(Cita, pk=request.POST.get("cita"), paciente=control.paciente)
    if control.abierto:
        control.vincular_cita(cita)
        messages.success(request, f"Control de {control.paciente.nombre_completo} unido a su cita.")
    return redirect(_volver(request))
