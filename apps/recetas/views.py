"""Récipes e indicaciones: se crean desde la ficha (pestaña Récipes) o desde una evolución. Solo odontólogos."""

from django.contrib import messages
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import F
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from apps.clinica.models import Evolucion
from apps.clinica.views import _anular, _contexto
from apps.cuentas.models import Rol
from apps.cuentas.permisos import solo_odontologo
from apps.firmas import imagen
from apps.pacientes.models import Paciente

from . import alergias, pdf
from .alergias import _normal
from .forms import (
    DatosProfesionalesForm, ItemFormSet, MedicamentoForm, PlantillaIndicacionesForm, RecipeForm,
)
from .models import ItemRecipe, Medicamento, PlantillaIndicaciones, Recipe

# Palabras de una prestación que sugieren una plantilla de indicaciones (por su nombre).
SUGERENCIAS = {
    "exodoncia": ("exodoncia", "extraccion", "cordal", "cordales"),
    "endodoncia": ("endodoncia", "conducto", "pulpectomia", "biopulpectomia", "necropulpectomia"),
    "blanqueamiento": ("blanqueamiento",),
    "restauraciones": ("resina", "restauracion", "obturacion", "amalgama"),
    "limpieza": ("limpieza", "tartrectomia", "profilaxis", "raspado", "curetaje", "periodon"),
    "implante": ("implante",),
}


def _plantilla_sugerida(evolucion):
    if not evolucion:
        return None
    textos = " ".join(_normal(i.prestacion.nombre) for i in evolucion.items_realizados.select_related("prestacion"))
    textos += " " + _normal(evolucion.texto)
    for plantilla in PlantillaIndicaciones.objects.filter(activo=True):
        nombre = _normal(plantilla.nombre)
        for clave, palabras in SUGERENCIAS.items():
            if clave in nombre and any(p in textos for p in palabras):
                return plantilla
    return None


# ------------------------------------------------------------------ lista


@solo_odontologo
def recipes(request, pk):
    paciente = get_object_or_404(Paciente, pk=pk)
    lista = paciente.recipes.select_related("profesional", "anulado_por", "evolucion").prefetch_related("items")
    return render(request, "recetas/recipes.html", _contexto(request, paciente, "recipes", "récipes", recipes=lista))


# ------------------------------------------------------------------ nuevo


@solo_odontologo
def recipe_nuevo(request, pk):
    paciente = get_object_or_404(Paciente, pk=pk)
    evolucion = None
    evo_id = request.POST.get("evolucion") or request.GET.get("evolucion")
    if evo_id:
        evolucion = get_object_or_404(Evolucion, pk=evo_id, paciente=paciente, anulado=False)

    estado, detalle = alergias.alergias_de(paciente)
    inicial = {"profesional": request.user if request.user.rol == Rol.ODONTOLOGO else
               (evolucion.profesional if evolucion else None)}
    sugerida = _plantilla_sugerida(evolucion)
    if sugerida:
        inicial.update(plantilla=sugerida, indicaciones=sugerida.texto)
    form = RecipeForm(request.POST or None, initial=inicial, pide_revision=estado != "no")
    items = ItemFormSet(request.POST or None, prefix="med")
    choques = []

    if request.method == "POST" and form.is_valid() and items.is_valid():
        filas = [f.cleaned_data for f in items if f.cleaned_data.get("medicamento")]
        if not filas and not form.cleaned_data["indicaciones"].strip():
            form.add_error(None, "Agrega al menos un medicamento o escribe las indicaciones.")
        else:
            choques = alergias.choques(detalle, [f["medicamento"] for f in filas]) if estado == "si" else []
            if choques and not request.POST.get("confirmo_choque"):
                form.add_error(None, "Revisa: un medicamento podría chocar con la alergia del paciente.")
            else:
                recipe = _guardar(request, paciente, evolucion, form, filas)
                messages.success(request, f"Récipe N.º {recipe.pk:06d} emitido.")
                return redirect("recetas:recipe", paciente.pk, recipe.pk)

    catalogo = list(Medicamento.objects.filter(activo=True).order_by("-usos", "nombre")
                    .values("nombre", "presentacion", "cantidad", "indicacion"))
    plantillas = {str(p.pk): {"nombre": p.nombre, "texto": p.texto}
                  for p in PlantillaIndicaciones.objects.filter(activo=True)}
    return render(request, "recetas/recipe_form.html", _contexto(
        request, paciente, "recipes", None, form=form, items=items, evolucion=evolucion,
        alergia_estado=estado, alergia_detalle=detalle, medicamentos_actuales=alergias.medicamentos_actuales(paciente),
        catalogo=catalogo, plantillas_json=plantillas, choques=choques, faltan=request.user.faltan_datos_recipe
        if request.user.rol == Rol.ODONTOLOGO else [],
    ))


@transaction.atomic
def _guardar(request, paciente, evolucion, form, filas):
    plantilla = form.cleaned_data.get("plantilla")
    recipe = form.save(commit=False)
    recipe.paciente = paciente
    recipe.evolucion = evolucion
    recipe.creado_por = request.user
    recipe.titulo_indicaciones = plantilla.nombre if plantilla and recipe.indicaciones.strip() else ""
    recipe.alergias = alergias.resumen_alergias(paciente)[:500]
    recipe.save()
    for n, f in enumerate(filas):
        ItemRecipe.objects.create(recipe=recipe, orden=n, medicamento=f["medicamento"].strip(),
                                  presentacion=f["presentacion"].strip(), cantidad=f["cantidad"],
                                  indicacion=f["indicacion"].strip())
        # La lista de frecuentes aprende sola: suma un uso o agrega el medicamento nuevo.
        nombre = f["medicamento"].strip()
        actualizados = Medicamento.objects.filter(nombre__iexact=nombre).update(usos=F("usos") + 1)
        if not actualizados:
            Medicamento.objects.create(nombre=nombre, presentacion=f["presentacion"].strip(), cantidad=f["cantidad"],
                                       indicacion=f["indicacion"].strip(), usos=1, creado_por=request.user)
    return recipe


# ------------------------------------------------------------------ ver, PDF, anular


def _obtener(pk, recipe_id):
    return get_object_or_404(Recipe.objects.select_related("paciente", "profesional"), pk=recipe_id, paciente_id=pk)


@solo_odontologo
def recipe_ver(request, pk, recipe_id):
    r = _obtener(pk, recipe_id)
    return render(request, "recetas/recipe.html", _contexto(
        request, r.paciente, "recipes", "récipe", r=r, formatos=pdf.FORMATOS))


@solo_odontologo
def recipe_pdf(request, pk, recipe_id, formato):
    r = _obtener(pk, recipe_id)
    if formato not in pdf.FORMATOS:
        raise Http404
    respuesta = HttpResponse(pdf.generar(r, formato), content_type="application/pdf")
    respuesta["Content-Disposition"] = f'inline; filename="{pdf.nombre_archivo(r, formato)}"'
    return respuesta


@solo_odontologo
@require_POST
def recipe_anular(request, pk, recipe_id):
    r = _obtener(pk, recipe_id)
    return _anular(request, r, reverse("recetas:recipe", args=[pk, r.pk]))


# ------------------------------------------------------------------ listas editables


@solo_odontologo
def medicamentos(request):
    return render(request, "recetas/medicamentos.html", {
        "medicamentos": Medicamento.objects.order_by("-activo", "nombre"), "zona": "recetas",
        "plantillas": PlantillaIndicaciones.objects.all(),
    })


@solo_odontologo
def medicamento_editar(request, medicamento_id=None):
    obj = get_object_or_404(Medicamento, pk=medicamento_id) if medicamento_id else None
    form = MedicamentoForm(request.POST or None, instance=obj)
    if request.method == "POST" and form.is_valid():
        nuevo = form.save(commit=False)
        if not nuevo.pk:
            nuevo.creado_por = request.user
        nuevo.save()
        messages.success(request, f"«{nuevo.nombre}» guardado. Los récipes ya emitidos no cambian.")
        return redirect("recetas:medicamentos")
    return render(request, "recetas/editar.html", {
        "form": form, "obj": obj, "zona": "recetas", "que": "medicamento",
        "titulo": obj.nombre if obj else "Nuevo medicamento",
    })


@solo_odontologo
def plantilla_editar(request, plantilla_id=None):
    obj = get_object_or_404(PlantillaIndicaciones, pk=plantilla_id) if plantilla_id else None
    form = PlantillaIndicacionesForm(request.POST or None, instance=obj)
    if request.method == "POST" and form.is_valid():
        nueva = form.save(commit=False)
        if not nueva.pk:
            nueva.creado_por = request.user
        nueva.save()
        messages.success(request, f"Indicaciones de «{nueva.nombre}» guardadas. Los récipes ya emitidos no cambian.")
        return redirect(reverse("recetas:medicamentos") + "#indicaciones")
    return render(request, "recetas/editar.html", {
        "form": form, "obj": obj, "zona": "recetas", "que": "plantilla",
        "titulo": f"Indicaciones: {obj.nombre}" if obj else "Nuevas indicaciones",
    })


# ------------------------------------------------------------------ datos del odontólogo


@solo_odontologo
def mis_datos(request):
    usuario = request.user
    form = DatosProfesionalesForm(request.POST or None, instance=usuario)
    error_firma = None
    if request.method == "POST" and form.is_valid():
        trazo = request.POST.get("trazo", "")
        try:
            png = imagen.procesar(trazo) if trazo else None
        except ValidationError as e:
            error_firma = " ".join(e.messages)
        else:
            form.save()
            if png:
                usuario.firma_recipe = png
                usuario.save(update_fields=["firma_recipe"])
            elif request.POST.get("quitar_firma"):
                usuario.firma_recipe = None
                usuario.save(update_fields=["firma_recipe"])
            messages.success(request, "Datos guardados. Saldrán en los récipes nuevos.")
            return redirect(request.GET.get("volver") or "recetas:mis_datos")
    return render(request, "recetas/mis_datos.html", {
        "form": form, "zona": "recetas", "error_firma": error_firma, "tiene_firma": bool(usuario.firma_recipe),
    })


@solo_odontologo
def mi_firma(request):
    if not request.user.firma_recipe:
        raise Http404
    return HttpResponse(bytes(request.user.firma_recipe), content_type="image/png")
