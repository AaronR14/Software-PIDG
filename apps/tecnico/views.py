"""Órdenes al técnico dental: funcionan como un récipe. Se crean desde la ficha
(pestaña Técnico dental) o desde un tratamiento del plan, se imprimen y listo.
Solo odontólogos. El pago al técnico dental lo hace el paciente aparte.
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
from .forms import TecnicoForm, OrdenForm
from .models import MATERIALES_FRECUENTES, TRABAJOS_FRECUENTES, Tecnico, OrdenTecnico


def _orden(pk, orden_id):
    return get_object_or_404(OrdenTecnico.objects.select_related(
        "paciente", "odontologo", "tecnico", "item_plan__prestacion", "anulado_por"), pk=orden_id, paciente_id=pk)


@solo_odontologo
def ordenes_paciente(request, pk):
    paciente = get_object_or_404(Paciente, pk=pk)
    lista = paciente.ordenes_tecnico.select_related("tecnico", "odontologo", "item_plan__prestacion")
    return render(request, "tecnico/ordenes_paciente.html", _contexto(
        request, paciente, "tecnico", "órdenes al técnico dental", ordenes=lista,
        hay_tecnicos=Tecnico.objects.filter(activo=True).exists(),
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
        o = OrdenTecnico.objects.filter(pk=copia_id, paciente=paciente).first()
        if o:
            inicial.update({c: getattr(o, c) for c in (
                "tecnico", "odontologo", "item_plan", "trabajo", "dientes", "material", "color", "adjuntos",
                "instrucciones", "entrega_fecha", "entrega_hora")})
    if "tecnico" not in inicial:
        ultima = OrdenTecnico.objects.filter(creado_por=request.user).order_by("-id").first()
        if ultima and ultima.tecnico.activo:
            inicial["tecnico"] = ultima.tecnico
    form = OrdenForm(request.POST or None, initial=inicial, paciente=paciente)
    if request.method == "POST" and form.is_valid():
        orden = form.save(commit=False)
        orden.paciente = paciente
        orden.creado_por = request.user
        orden.save()
        messages.success(request, f"Orden al técnico dental N.º {orden.numero} emitida. Imprímela para que viaje con el trabajo.")
        return redirect("tecnico:orden", paciente.pk, orden.pk)
    return render(request, "tecnico/orden_form.html", _contexto(
        request, paciente, "tecnico", None, form=form, trabajos=TRABAJOS_FRECUENTES,
        materiales=MATERIALES_FRECUENTES,
        dias_lab={str(l.pk): l.dias_habituales for l in Tecnico.objects.filter(activo=True) if l.dias_habituales},
    ))


@solo_odontologo
def orden_ver(request, pk, orden_id):
    o = _orden(pk, orden_id)
    return render(request, "tecnico/orden.html", _contexto(
        request, o.paciente, "tecnico", "orden al técnico dental", o=o))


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
    return _anular(request, o, reverse("tecnico:orden", args=[pk, o.pk]))


# ------------------------------------------------------------------ lista de técnicos dentales


@solo_odontologo
def tecnicos(request):
    return render(request, "tecnico/tecnicos.html", {
        "tecnicos": Tecnico.objects.order_by("-activo", "nombre"),
    })


@solo_odontologo
def tecnico_editar(request, lab_id=None):
    obj = get_object_or_404(Tecnico, pk=lab_id) if lab_id else None
    form = TecnicoForm(request.POST or None, instance=obj)
    if request.method == "POST" and form.is_valid():
        nuevo = form.save(commit=False)
        if not nuevo.pk:
            nuevo.creado_por = request.user
        nuevo.save()
        messages.success(request, f"Técnico «{nuevo.nombre}» guardado.")
        destino = request.GET.get("volver", "")
        if destino.startswith("/") and not destino.startswith("//"):
            return redirect(destino)
        return redirect("tecnico:tecnicos")
    return render(request, "tecnico/tecnico_form.html", {"form": form, "obj": obj})
