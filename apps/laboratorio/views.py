"""Órdenes de laboratorio.

- Odontólogos: crean y editan órdenes desde la ficha (pestaña Laboratorio) o
  desde un tratamiento del plan.
- Todos (también recepción): ven la lista de órdenes pendientes, marcan envíos
  y llegadas, cargan el costo y el pago al laboratorio, e imprimen el PDF.
"""

from datetime import timedelta

from django.contrib import messages
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.db.models import Case, IntegerField, Sum, Value, When
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from apps.clinica.views import _anular, _contexto
from apps.cuentas.models import Rol, Usuario
from apps.cuentas.permisos import cualquier_rol, solo_odontologo
from apps.pacientes.models import Paciente

from . import pdf
from .forms import CostoForm, EstadoForm, LaboratorioForm, OrdenForm
from .models import (
    MATERIALES_FRECUENTES, PENDIENTES, TRABAJOS_FRECUENTES, Estado, Laboratorio, MovimientoOrden, OrdenLaboratorio,
)


def _es_odontologo(user):
    return user.is_superuser or user.rol == Rol.ODONTOLOGO


def _orden(orden_id):
    return get_object_or_404(OrdenLaboratorio.objects.select_related(
        "paciente", "odontologo", "laboratorio", "item_plan__prestacion", "anulado_por"), pk=orden_id)


def _por_vencimiento(qs):
    """Primero las que tienen fecha de entrega (la más próxima arriba), luego las que no."""
    return qs.annotate(sin_fecha=Case(When(entrega_fecha__isnull=True, then=Value(1)), default=Value(0),
                                      output_field=IntegerField())).order_by("sin_fecha", "entrega_fecha",
                                                                             "entrega_hora", "id")


# ------------------------------------------------------------------ ficha del paciente


@solo_odontologo
def ordenes_paciente(request, pk):
    paciente = get_object_or_404(Paciente, pk=pk)
    lista = paciente.ordenes_laboratorio.select_related("laboratorio", "odontologo", "item_plan__prestacion")
    return render(request, "laboratorio/ordenes_paciente.html", _contexto(
        request, paciente, "laboratorio", "órdenes de laboratorio", ordenes=lista,
        hay_laboratorios=Laboratorio.objects.filter(activo=True).exists(),
    ))


def _contexto_form(form):
    return {"form": form, "trabajos": TRABAJOS_FRECUENTES, "materiales": MATERIALES_FRECUENTES,
            "dias_lab": {str(l.pk): l.dias_habituales for l in Laboratorio.objects.filter(activo=True)
                         if l.dias_habituales}}


@solo_odontologo
def orden_nueva(request, pk):
    paciente = get_object_or_404(Paciente, pk=pk)
    inicial = {"odontologo": request.user if request.user.rol == Rol.ODONTOLOGO else None}
    item_id = request.GET.get("item")
    if item_id and item_id.isdigit():
        from apps.clinica.models import ItemPlan

        item = ItemPlan.objects.filter(pk=item_id, plan__paciente=paciente).select_related("prestacion", "plan").first()
        if item:
            inicial.update(item_plan=item, trabajo=item.prestacion.nombre,
                           dientes=str(item.diente) if item.diente else "",
                           odontologo=item.plan.profesional or inicial["odontologo"])
    ultima = OrdenLaboratorio.objects.filter(creado_por=request.user).order_by("-id").first()
    if ultima and ultima.laboratorio.activo:
        inicial["laboratorio"] = ultima.laboratorio
    form = OrdenForm(request.POST or None, initial=inicial, paciente=paciente)
    if request.method == "POST" and form.is_valid():
        orden = form.save(commit=False)
        orden.paciente = paciente
        orden.creado_por = request.user
        orden.save()
        MovimientoOrden.objects.create(orden=orden, a=Estado.POR_ENVIAR, fecha=orden.fecha_orden,
                                       nota="Orden creada", creado_por=request.user)
        messages.success(request, f"Orden N.º {orden.numero} creada. Imprímela para que viaje con el trabajo.")
        return redirect("laboratorio:orden", orden.pk)
    return render(request, "laboratorio/orden_form.html", _contexto(
        request, paciente, "laboratorio", None, orden=None, **_contexto_form(form)))


@solo_odontologo
def orden_editar(request, orden_id):
    orden = _orden(orden_id)
    if orden.anulado:
        messages.error(request, "La orden está anulada.")
        return redirect("laboratorio:orden", orden.pk)
    odontologo_antes = orden.odontologo_id
    form = OrdenForm(request.POST or None, instance=orden, paciente=orden.paciente)
    if request.method == "POST" and form.is_valid():
        orden = form.save(commit=False)
        if orden.odontologo_id != odontologo_antes:
            orden.porcentaje_clinica = None  # se toma el del nuevo odontólogo
        orden.save()
        messages.success(request, "Orden actualizada.")
        return redirect("laboratorio:orden", orden.pk)
    return render(request, "laboratorio/orden_form.html", _contexto(
        request, orden.paciente, "laboratorio", None, orden=orden, **_contexto_form(form)))


# ------------------------------------------------------------------ ver, PDF, estados


@cualquier_rol
def orden_ver(request, orden_id):
    orden = _orden(orden_id)
    return render(request, "laboratorio/orden.html", {
        "o": orden, "zona": "laboratorio", "es_odontologo": _es_odontologo(request.user),
        "movimientos": orden.movimientos.select_related("creado_por"),
        "form_costo": CostoForm(instance=orden), "hoy": timezone.localdate(),
    })


@cualquier_rol
def orden_pdf(request, orden_id):
    orden = _orden(orden_id)
    respuesta = HttpResponse(pdf.generar(orden), content_type="application/pdf")
    respuesta["Content-Disposition"] = f'inline; filename="{pdf.nombre_archivo(orden)}"'
    return respuesta


def _volver(request, orden):
    destino = request.POST.get("volver", "")
    if destino.startswith("/") and not destino.startswith("//"):
        return redirect(destino)
    return redirect("laboratorio:orden", orden.pk)


@cualquier_rol
@require_POST
def orden_estado(request, orden_id):
    orden = _orden(orden_id)
    form = EstadoForm(request.POST)
    if not form.is_valid():
        messages.error(request, "Revisa la fecha.")
        return _volver(request, orden)
    try:
        nuevo = form.cleaned_data["estado"]
        orden.cambiar_estado(nuevo, request.user, form.cleaned_data["nota"], form.cleaned_data["fecha"])
    except ValidationError as e:
        messages.error(request, " ".join(e.messages))
    else:
        messages.success(request, f"Orden N.º {orden.numero} ({orden.paciente}): {orden.get_estado_display().lower()}.")
    return _volver(request, orden)


@cualquier_rol
@require_POST
def orden_costo(request, orden_id):
    orden = _orden(orden_id)
    if orden.anulado:
        raise PermissionDenied
    form = CostoForm(request.POST, instance=orden)
    if form.is_valid():
        form.save()
        messages.success(request, "Costo guardado.")
    else:
        messages.error(request, "Revisa el costo: " + " ".join(e for errs in form.errors.values() for e in errs))
    return redirect(reverse("laboratorio:orden", args=[orden.pk]) + "#costo")


@solo_odontologo
@require_POST
def orden_anular(request, orden_id):
    orden = _orden(orden_id)
    return _anular(request, orden, reverse("laboratorio:orden", args=[orden.pk]))


# ------------------------------------------------------------------ lista general

VISTAS = [
    ("pendientes", "Pendientes"),
    ("por_enviar", "Por enviar"),
    ("en_laboratorio", "En el laboratorio"),
    ("por_colocar", "Por colocar"),
    ("por_pagar", "Por pagar al laboratorio"),
    ("todas", "Todas"),
]


@cualquier_rol
def lista(request):
    vista = request.GET.get("vista", "pendientes")
    if vista not in dict(VISTAS):
        vista = "pendientes"
    qs = OrdenLaboratorio.objects.select_related("paciente", "odontologo", "laboratorio")
    base = qs.vigentes()
    filtros = {
        "pendientes": base.filter(estado__in=PENDIENTES),
        "por_enviar": base.filter(estado=Estado.POR_ENVIAR),
        "en_laboratorio": base.filter(estado__in=(Estado.ENVIADA, Estado.PRUEBA)),
        "por_colocar": base.filter(estado=Estado.RECIBIDA),
        "por_pagar": base.filter(costo__gt=0, pagada_laboratorio__isnull=True).exclude(estado=Estado.POR_ENVIAR),
        "todas": qs,
    }
    ordenes = filtros[vista]
    lab_id, odo_id = request.GET.get("laboratorio", ""), request.GET.get("odontologo", "")
    if lab_id.isdigit():
        ordenes = ordenes.filter(laboratorio_id=lab_id)
    if odo_id.isdigit():
        ordenes = ordenes.filter(odontologo_id=odo_id)
    ordenes = ordenes.order_by("-fecha_orden", "-id") if vista == "todas" else _por_vencimiento(ordenes)

    hoy = timezone.localdate()
    cuentas = {v: f.count() for v, f in filtros.items() if v != "todas"}
    atrasadas = base.filter(estado=Estado.ENVIADA, entrega_fecha__lt=hoy).count()
    deuda = filtros["por_pagar"].aggregate(s=Sum("costo"))["s"] or 0
    return render(request, "laboratorio/lista.html", {
        "ordenes": ordenes[:300], "vista": vista, "vistas": [(v, n, cuentas.get(v)) for v, n in VISTAS],
        "laboratorios": Laboratorio.objects.all(), "odontologos": Usuario.objects.filter(rol=Rol.ODONTOLOGO),
        "lab_id": lab_id, "odo_id": odo_id, "atrasadas": atrasadas, "deuda": deuda, "hoy": hoy,
        "manana": hoy + timedelta(days=1), "es_odontologo": _es_odontologo(request.user),
    })


# ------------------------------------------------------------------ laboratorios


@cualquier_rol
def laboratorios(request):
    return render(request, "laboratorio/laboratorios.html", {
        "laboratorios": Laboratorio.objects.order_by("-activo", "nombre"),
        "zona": "laboratorio",
    })


@cualquier_rol
def laboratorio_editar(request, lab_id=None):
    obj = get_object_or_404(Laboratorio, pk=lab_id) if lab_id else None
    form = LaboratorioForm(request.POST or None, instance=obj)
    if request.method == "POST" and form.is_valid():
        nuevo = form.save(commit=False)
        if not nuevo.pk:
            nuevo.creado_por = request.user
        nuevo.save()
        messages.success(request, f"Laboratorio «{nuevo.nombre}» guardado.")
        destino = request.GET.get("volver", "")
        if destino.startswith("/") and not destino.startswith("//"):
            return redirect(destino)
        return redirect("laboratorio:laboratorios")
    return render(request, "laboratorio/laboratorio_form.html", {
        "form": form, "obj": obj, "zona": "laboratorio",
    })
