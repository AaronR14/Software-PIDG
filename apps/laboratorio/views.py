"""Órdenes de laboratorio: funcionan como un récipe. Se crean desde la ficha
(pestaña Laboratorio) o desde un tratamiento del plan, se imprimen y listo.
Solo odontólogos. El pago al laboratorio lo hace el paciente aparte.
"""

from django.contrib import messages
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from apps.clinica.views import _anular, _contexto
from apps.cuentas.models import Rol
from apps.cuentas.permisos import solo_odontologo
from apps.pacientes.models import Paciente

from . import pdf
from .forms import LaboratorioForm, OrdenForm
from .models import MATERIALES_FRECUENTES, TRABAJOS_FRECUENTES, Laboratorio, OrdenLaboratorio


def _orden(pk, orden_id):
    return get_object_or_404(OrdenLaboratorio.objects.select_related(
        "paciente", "odontologo", "laboratorio", "item_plan__prestacion", "anulado_por"), pk=orden_id, paciente_id=pk)


@solo_odontologo
def ordenes_paciente(request, pk):
    paciente = get_object_or_404(Paciente, pk=pk)
    lista = paciente.ordenes_laboratorio.select_related("laboratorio", "odontologo", "item_plan__prestacion")
    return render(request, "laboratorio/ordenes_paciente.html", _contexto(
        request, paciente, "laboratorio", "órdenes de laboratorio", ordenes=lista,
        hay_laboratorios=Laboratorio.objects.filter(activo=True).exists(),
    ))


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
    copia_id = request.GET.get("copiar")
    if copia_id and copia_id.isdigit():  # «Hacer otra igual» tras anular una con error
        o = OrdenLaboratorio.objects.filter(pk=copia_id, paciente=paciente).first()
        if o:
            inicial.update({c: getattr(o, c) for c in (
                "laboratorio", "odontologo", "item_plan", "trabajo", "dientes", "material", "color", "adjuntos",
                "instrucciones", "entrega_fecha", "entrega_hora")})
    if "laboratorio" not in inicial:
        ultima = OrdenLaboratorio.objects.filter(creado_por=request.user).order_by("-id").first()
        if ultima and ultima.laboratorio.activo:
            inicial["laboratorio"] = ultima.laboratorio
    form = OrdenForm(request.POST or None, initial=inicial, paciente=paciente)
    if request.method == "POST" and form.is_valid():
        orden = form.save(commit=False)
        orden.paciente = paciente
        orden.creado_por = request.user
        orden.save()
        messages.success(request, f"Orden de laboratorio N.º {orden.numero} emitida. Imprímela para que viaje con el trabajo.")
        return redirect("laboratorio:orden", paciente.pk, orden.pk)
    return render(request, "laboratorio/orden_form.html", _contexto(
        request, paciente, "laboratorio", None, form=form, trabajos=TRABAJOS_FRECUENTES,
        materiales=MATERIALES_FRECUENTES,
        dias_lab={str(l.pk): l.dias_habituales for l in Laboratorio.objects.filter(activo=True) if l.dias_habituales},
    ))


@solo_odontologo
def orden_ver(request, pk, orden_id):
    o = _orden(pk, orden_id)
    return render(request, "laboratorio/orden.html", _contexto(
        request, o.paciente, "laboratorio", "orden de laboratorio", o=o))


@solo_odontologo
def orden_pdf(request, pk, orden_id):
    o = _orden(pk, orden_id)
    respuesta = HttpResponse(pdf.generar(o), content_type="application/pdf")
    respuesta["Content-Disposition"] = f'inline; filename="{pdf.nombre_archivo(o)}"'
    return respuesta


@solo_odontologo
@require_POST
def orden_anular(request, pk, orden_id):
    o = _orden(pk, orden_id)
    return _anular(request, o, reverse("laboratorio:orden", args=[pk, o.pk]))


# ------------------------------------------------------------------ lista de laboratorios


@solo_odontologo
def laboratorios(request):
    return render(request, "laboratorio/laboratorios.html", {
        "laboratorios": Laboratorio.objects.order_by("-activo", "nombre"),
    })


@solo_odontologo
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
    return render(request, "laboratorio/laboratorio_form.html", {"form": form, "obj": obj})
