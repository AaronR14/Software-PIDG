"""Órdenes de exámenes de laboratorio clínico: como un récipe. Solo odontólogos."""

from django.contrib import messages
from django.db import transaction
from django.db.models import F
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from apps.clinica.views import _anular, _contexto
from apps.cuentas.models import Rol
from apps.cuentas.permisos import solo_odontologo
from apps.pacientes.models import Paciente

from . import pdf
from .forms import ExamenForm, OrdenForm
from .models import Categoria, Examen, OrdenExamenes


@solo_odontologo
def ordenes(request, pk):
    paciente = get_object_or_404(Paciente, pk=pk)
    lista = paciente.ordenes_examenes.select_related("profesional", "anulado_por")
    return render(request, "examenes/ordenes.html", _contexto(
        request, paciente, "examenes", "órdenes de exámenes", ordenes=lista))


def _grupos(form):
    """[(categoría, [checkbox])] para mostrar la lista agrupada."""
    por_id = {str(e.pk): e for e in form.fields["examenes_ids"].queryset}
    grupos = {c: [] for c, _ in Categoria.choices}
    for casilla in form["examenes_ids"]:
        e = por_id.get(str(casilla.data["value"]))
        if e:
            grupos[e.categoria].append((casilla, e.preoperatorio))
    nombres = dict(Categoria.choices)
    return [(nombres[c], items) for c, items in grupos.items() if items]


@solo_odontologo
def orden_nueva(request, pk):
    paciente = get_object_or_404(Paciente, pk=pk)
    inicial = {"profesional": request.user if request.user.rol == Rol.ODONTOLOGO else None}
    copia = request.GET.get("copiar")
    if copia and copia.isdigit():
        o = OrdenExamenes.objects.filter(pk=copia, paciente=paciente).first()
        if o:
            nombres = [n for _, n in o.examenes]
            inicial.update(profesional=o.profesional, motivo=o.motivo, indicaciones=o.indicaciones,
                           examenes_ids=list(Examen.objects.filter(nombre__in=nombres, activo=True)))
            conocidos = set(Examen.objects.filter(nombre__in=nombres, activo=True).values_list("nombre", flat=True))
            inicial["otros"] = ", ".join(n for n in nombres if n not in conocidos)
    form = OrdenForm(request.POST or None, initial=inicial)
    if request.method == "POST" and form.is_valid():
        orden = _guardar(request, paciente, form)
        messages.success(request, f"Orden de exámenes N.º {orden.pk:06d} emitida.")
        return redirect("examenes:orden", paciente.pk, orden.pk)
    return render(request, "examenes/orden_form.html", _contexto(
        request, paciente, "examenes", None, form=form, grupos=_grupos(form),
        faltan=request.user.faltan_datos_recipe if request.user.rol == Rol.ODONTOLOGO else []))


@transaction.atomic
def _guardar(request, paciente, form):
    posicion = {c: n for n, (c, _) in enumerate(Categoria.choices)}
    elegidos = sorted(form.cleaned_data["examenes_ids"], key=lambda e: (posicion.get(e.categoria, 99), e.orden, e.nombre))
    filas = [[e.categoria, e.nombre] for e in elegidos]
    for nombre in form.otros_nombres():
        existente = Examen.objects.filter(nombre__iexact=nombre).first()
        if existente is None:  # la lista aprende sola
            existente = Examen.objects.create(nombre=nombre, creado_por=request.user)
        if existente not in elegidos:
            elegidos.append(existente)
            filas.append([existente.categoria, existente.nombre])
    Examen.objects.filter(pk__in=[e.pk for e in elegidos]).update(usos=F("usos") + 1)
    orden = form.save(commit=False)
    orden.paciente = paciente
    orden.examenes = filas
    orden.creado_por = request.user
    orden.save()
    return orden


def _obtener(pk, orden_id):
    return get_object_or_404(OrdenExamenes.objects.select_related("paciente", "profesional", "anulado_por"),
                             pk=orden_id, paciente_id=pk)


@solo_odontologo
def orden_ver(request, pk, orden_id):
    o = _obtener(pk, orden_id)
    return render(request, "examenes/orden.html", _contexto(request, o.paciente, "examenes", "orden de exámenes", o=o))


@solo_odontologo
def orden_pdf(request, pk, orden_id):
    o = _obtener(pk, orden_id)
    respuesta = HttpResponse(pdf.generar(o), content_type="application/pdf")
    respuesta["Content-Disposition"] = f'inline; filename="{pdf.nombre_archivo(o)}"'
    return respuesta


@solo_odontologo
@require_POST
def orden_anular(request, pk, orden_id):
    o = _obtener(pk, orden_id)
    return _anular(request, o, reverse("examenes:orden", args=[pk, o.pk]))


@solo_odontologo
def lista_examenes(request):
    posicion = {c: n for n, (c, _) in enumerate(Categoria.choices)}
    examenes = sorted(Examen.objects.all(), key=lambda e: (not e.activo, posicion.get(e.categoria, 99), e.orden, e.nombre))
    return render(request, "examenes/lista.html", {"examenes": examenes})


@solo_odontologo
def examen_editar(request, examen_id=None):
    obj = get_object_or_404(Examen, pk=examen_id) if examen_id else None
    form = ExamenForm(request.POST or None, instance=obj)
    if request.method == "POST" and form.is_valid():
        nuevo = form.save(commit=False)
        if not nuevo.pk:
            nuevo.creado_por = request.user
        nuevo.save()
        messages.success(request, f"«{nuevo.nombre}» guardado. Las órdenes ya emitidas no cambian.")
        return redirect("examenes:lista")
    return render(request, "examenes/examen_form.html", {"form": form, "obj": obj})
