"""Agenda: semana o día, crear y mover citas, cambiar estado y recordatorio por WhatsApp."""

from datetime import date, datetime, timedelta

from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from apps.cuentas.permisos import cualquier_rol
from apps.pacientes.models import Paciente

from .forms import CitaForm, odontologos
from .models import Cita, EstadoCita
from .whatsapp import enlace_recordatorio

# Estados que solo tienen sentido cuando la hora de la cita ya llegó.
ESTADOS_DESPUES_DE_INICIO = {EstadoCita.ATENDIDA, EstadoCita.NO_ASISTIO}
# Botones de cambio rápido que se muestran en cada cita, según su estado actual.
SIGUIENTES = {
    EstadoCita.AGENDADA: [EstadoCita.CONFIRMADA, EstadoCita.ATENDIDA, EstadoCita.NO_ASISTIO, EstadoCita.CANCELADA],
    EstadoCita.CONFIRMADA: [EstadoCita.ATENDIDA, EstadoCita.NO_ASISTIO, EstadoCita.CANCELADA],
    EstadoCita.ATENDIDA: [],
    EstadoCita.NO_ASISTIO: [EstadoCita.AGENDADA],
    EstadoCita.CANCELADA: [EstadoCita.AGENDADA],
}


def _fecha_param(request, nombre):
    try:
        return date.fromisoformat(request.GET.get(nombre, ""))
    except ValueError:
        return timezone.localdate()


def _volver(request, defecto):
    siguiente = request.POST.get("siguiente") or request.GET.get("siguiente")
    if siguiente and url_has_allowed_host_and_scheme(siguiente, {request.get_host()}, request.is_secure()):
        return siguiente
    return defecto


def _preparar(citas, ahora):
    """Agrega a cada cita los datos que la plantilla necesita para sus botones."""
    for c in citas:
        c.empezo = c.inicio <= ahora
        c.siguientes = [
            (e, EstadoCita(e).label) for e in SIGUIENTES.get(c.estado, [])
            if c.empezo or e not in ESTADOS_DESPUES_DE_INICIO
        ]
        c.puede_recordar = (
            bool(c.paciente.telefono) and not c.empezo
            and c.estado in (EstadoCita.AGENDADA, EstadoCita.CONFIRMADA)
        )
    return citas


def _filtro_profesional(request):
    """Odontólogo elegido en el filtro de la agenda, o None para ver a todos.

    Sin parámetro, un odontólogo ve su propia agenda y recepción ve la de todos.
    `?profesional=todos` muestra a todos.
    """
    valor = request.GET.get("profesional")
    if valor is None:
        return request.user if request.user.es_odontologo else None
    if valor.isdigit():
        return odontologos().filter(pk=valor).first()
    return None


def _contexto_filtro(request, profesional):
    return {
        "profesional": profesional,
        "odontologos": odontologos(),
        "param_profesional": f"&profesional={profesional.pk if profesional else 'todos'}",
    }


def _citas_entre(desde, hasta, profesional=None):
    inicio = timezone.make_aware(datetime.combine(desde, datetime.min.time()))
    fin = timezone.make_aware(datetime.combine(hasta, datetime.min.time()))
    qs = Cita.objects.filter(inicio__gte=inicio, inicio__lt=fin).select_related("paciente", "profesional")
    if profesional:
        qs = qs.filter(profesional=profesional)
    return list(qs)


@cualquier_rol
def semana(request):
    ref = _fecha_param(request, "fecha")
    lunes = ref - timedelta(days=ref.weekday())
    hoy = timezone.localdate()
    profesional = _filtro_profesional(request)
    citas = _preparar(_citas_entre(lunes, lunes + timedelta(days=7), profesional), timezone.now())

    dias = []
    for i in range(7):
        d = lunes + timedelta(days=i)
        del_dia = [c for c in citas if timezone.localtime(c.inicio).date() == d]
        if i == 6 and not del_dia:
            continue  # el domingo solo aparece si tiene citas
        dias.append({"fecha": d, "citas": del_dia, "es_hoy": d == hoy})

    return render(request, "agenda/semana.html", {
        "lunes": lunes,
        "domingo": lunes + timedelta(days=6),
        "anterior": lunes - timedelta(days=7),
        "siguiente": lunes + timedelta(days=7),
        "hoy": hoy,
        "dias": dias,
        "total": len([c for c in citas if c.estado != EstadoCita.CANCELADA]),
        "volver": request.get_full_path(),
        **_contexto_filtro(request, profesional),
    })


@cualquier_rol
def dia(request):
    d = _fecha_param(request, "fecha")
    profesional = _filtro_profesional(request)
    citas = _preparar(_citas_entre(d, d + timedelta(days=1), profesional), timezone.now())
    return render(request, "agenda/dia.html", {
        "dia": d,
        "anterior": d - timedelta(days=1),
        "siguiente": d + timedelta(days=1),
        "hoy": timezone.localdate(),
        "citas": citas,
        "volver": request.get_full_path(),
        **_contexto_filtro(request, profesional),
    })


@cualquier_rol
def nueva(request):
    inicial = {}
    if request.GET.get("paciente"):
        inicial["paciente"] = Paciente.objects.filter(pk=request.GET["paciente"]).first()
    if request.GET.get("fecha"):
        inicial["fecha"] = _fecha_param(request, "fecha")
    if request.GET.get("profesional", "").isdigit():
        inicial["profesional"] = odontologos().filter(pk=request.GET["profesional"]).first()
    elif request.user.es_odontologo:
        inicial["profesional"] = request.user
    form = CitaForm(request.POST or None, initial=inicial)
    if request.method == "POST" and form.is_valid():
        cita = form.save(commit=False)
        cita.creado_por = request.user
        cita.save()
        messages.success(request, f"Cita agendada para {cita.paciente.nombre_completo}.")
        return redirect(_semana_de(cita))
    return render(request, "agenda/form.html", {"form": form})


@cualquier_rol
def editar(request, pk):
    cita = get_object_or_404(Cita.objects.select_related("paciente"), pk=pk)
    inicio_antes = cita.inicio
    form = CitaForm(request.POST or None, instance=cita)
    if request.method == "POST" and form.is_valid():
        cita = form.save(commit=False)
        if cita.inicio != inicio_antes:
            cita.recordatorio_enviado_en = None  # cambió la hora: hay que avisar de nuevo
        if cita.estado in ESTADOS_DESPUES_DE_INICIO and cita.inicio > timezone.now():
            form.add_error("estado", "Esta cita todavía no empieza.")
        else:
            cita.save()
            messages.success(request, "Cita actualizada.")
            return redirect(_semana_de(cita))
    return render(request, "agenda/form.html", {"form": form, "cita": cita})


@require_POST
@cualquier_rol
def cambiar_estado(request, pk):
    cita = get_object_or_404(Cita.objects.select_related("paciente"), pk=pk)
    nuevo = request.POST.get("estado")
    if nuevo not in EstadoCita.values:
        messages.error(request, "Estado no válido.")
    elif nuevo in ESTADOS_DESPUES_DE_INICIO and cita.inicio > timezone.now():
        messages.error(request, "No se puede marcar como atendida o no asistió una cita que aún no empieza.")
    else:
        cita.estado = nuevo
        cita.save(update_fields=["estado"])
        messages.success(request, f"{cita.paciente.nombre_completo}: {cita.get_estado_display().lower()}.")
    return redirect(_volver(request, _semana_de(cita)))


@require_POST
@cualquier_rol
def recordatorio(request, pk):
    """Marca el recordatorio como enviado y abre WhatsApp con el mensaje escrito."""
    cita = get_object_or_404(Cita.objects.select_related("paciente"), pk=pk)
    enlace = enlace_recordatorio(cita)
    if not enlace:
        messages.error(request, f"{cita.paciente.nombre_completo} no tiene teléfono registrado.")
        return redirect(_volver(request, _semana_de(cita)))
    cita.recordatorio_enviado_en = timezone.now()
    cita.save(update_fields=["recordatorio_enviado_en"])
    return redirect(enlace)


def _semana_de(cita):
    from django.urls import reverse

    url = f"{reverse('agenda:semana')}?fecha={timezone.localtime(cita.inicio).date().isoformat()}"
    return f"{url}&profesional={cita.profesional_id or 'todos'}"
