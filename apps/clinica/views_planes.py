"""Planes de tratamiento y presupuestos.

Los odontólogos crean y editan planes desde la ficha clínica. Recepción no
entra a la ficha, pero ve la lista de planes en el detalle del paciente y
puede descargar el presupuesto en PDF para entregarlo o cobrar.
"""

from decimal import Decimal, InvalidOperation

from django.contrib import messages
from django.core.exceptions import ValidationError
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.text import slugify
from django.views.decorators.http import require_POST

from apps.cuentas.models import Rol, registrar_acceso
from apps.cuentas.permisos import cualquier_rol, solo_administrador, solo_odontologo
from apps.pacientes.models import Paciente

from . import odontograma, presupuesto
from apps.controles.intervalos import Unidad

from .forms import DescuentoPlanForm, ItemPlanForm, MaterialCasaDentalForm, PlanForm, PrestacionForm
from .models import EstadoItem, EstadoPlan, ItemPlan, MaterialCasaDental, PlanTratamiento, Prestacion
from .views import _anular, _contexto

# Cambios de estado que se ofrecen como botones según el estado actual.
TRANSICIONES = {
    EstadoPlan.BORRADOR: [EstadoPlan.PRESENTADO, EstadoPlan.ACEPTADO, EstadoPlan.NO_ACEPTADO],
    EstadoPlan.PRESENTADO: [EstadoPlan.ACEPTADO, EstadoPlan.NO_ACEPTADO, EstadoPlan.BORRADOR],
    EstadoPlan.ACEPTADO: [EstadoPlan.PRESENTADO, EstadoPlan.TERMINADO],
    EstadoPlan.EN_CURSO: [EstadoPlan.TERMINADO],
    EstadoPlan.TERMINADO: [EstadoPlan.EN_CURSO],
    EstadoPlan.NO_ACEPTADO: [EstadoPlan.PRESENTADO],
}
ETIQUETAS = {
    EstadoPlan.BORRADOR: "Volver a borrador",
    EstadoPlan.PRESENTADO: "Marcar presentado",
    EstadoPlan.ACEPTADO: "Paciente aceptó",
    EstadoPlan.EN_CURSO: "Reabrir",
    EstadoPlan.TERMINADO: "Cerrar plan",
    EstadoPlan.NO_ACEPTADO: "No aceptado",
}


def _plan(pk, plan_id):
    return get_object_or_404(PlanTratamiento.objects.select_related("paciente", "profesional"),
                             pk=plan_id, paciente_id=pk)


@solo_odontologo
def planes(request, pk):
    paciente = get_object_or_404(Paciente, pk=pk)
    form = PlanForm(request.POST or None, initial={"profesional": request.user if request.user.rol == Rol.ODONTOLOGO else None})
    if request.method == "POST" and form.is_valid():
        plan = form.save(commit=False)
        plan.paciente = paciente
        plan.creado_por = request.user
        plan.save()
        messages.success(request, "Plan creado. Agrega los tratamientos.")
        return redirect("clinica:plan", paciente.pk, plan.pk)
    lista = paciente.planes.select_related("profesional").prefetch_related("items__prestacion")
    return render(request, "clinica/planes.html", _contexto(
        request, paciente, "planes", "planes de tratamiento", form=form, planes=lista,
        hay_prestaciones=Prestacion.objects.filter(activo=True).exists(),
    ))


@solo_odontologo
def plan_detalle(request, pk, plan_id):
    plan = _plan(pk, plan_id)
    paciente = plan.paciente
    dientes = odontograma.dientes_de(paciente.denticion_efectiva)
    form = ItemPlanForm(request.POST or None, dientes=dientes, initial={
        "fase": request.GET.get("fase") or (plan.items.vigentes().order_by("-fase").values_list("fase", flat=True).first() or 1),
        "diente": request.GET.get("diente"),
    })
    if request.method == "POST":
        if not plan.editable:
            messages.error(request, "El plan está cerrado: reábrelo para agregar tratamientos.")
            return redirect("clinica:plan", pk, plan.pk)
        if form.is_valid():
            item = form.save(commit=False)
            item.plan = plan
            item.creado_por = request.user
            item.orden = plan.items.count()
            item.save()
            messages.success(request, f"Agregado: {item}.")
            return redirect(f"{reverse('clinica:plan', args=[pk, plan.pk])}?fase={item.fase}")

    items = list(plan.items_vigentes().select_related("prestacion", "evolucion")
                 .prefetch_related("materiales", "ordenes_tecnico__tecnico"))
    from apps.caja.aplicaciones import anotar

    anotar(items)
    form_material = _form_material(request, plan, items)
    return render(request, "clinica/plan.html", _contexto(
        request, paciente, "planes", "plan de tratamiento",
        plan=plan, form=form, fases=plan.fases(items), form_material=form_material,
        casas_dentales=MaterialCasaDental.objects.vigentes().order_by().values_list("casa_dental", flat=True).distinct(),
        total_materiales=sum((i.monto_materiales for i in items), Decimal("0")),
        anulados=plan.items.anulados().select_related("prestacion", "anulado_por"),
        form_descuento=DescuentoPlanForm(plan=plan),
        form_plan=PlanForm(instance=plan, prefix="plan"),
        transiciones=[(e, ETIQUETAS[e]) for e in TRANSICIONES.get(plan.estado, [])],
        formatos=presupuesto.FORMATOS,
        con_caras=list(Prestacion.objects.filter(usa_caras=True).values_list("pk", flat=True)),
        control_precios={p: [c, u] for p, c, u in Prestacion.objects.filter(activo=True)
                         .values_list("pk", "control_cantidad", "control_unidad")},
        unidades=Unidad.choices,
        n_pendientes=sum(1 for i in items if i.estado == EstadoItem.PENDIENTE),
        firma=plan.firmas.vigentes().select_related("recogida_por").first(),
        svg=odontograma.svg(paciente.denticion_efectiva,
                            paciente.odontograma.vigentes().order_by("creado_en", "id"), interactivo=False),
    ))


def _form_material(request, plan, items, data=None):
    """Formulario de material de casa dental, con el tratamiento y el odontólogo ya sugeridos."""
    item = next((i for i in items if str(i.pk) == request.GET.get("item")), None)
    sugerido = None
    if request.user.rol == Rol.ODONTOLOGO:
        sugerido = request.user
    if item and item.evolucion_id:
        sugerido = item.evolucion.profesional
    elif plan.profesional_id:
        sugerido = plan.profesional
    return MaterialCasaDentalForm(data, plan=plan, prefix="material",
                                  initial={"item": item, "odontologo": sugerido})


@solo_odontologo
@require_POST
def material_agregar(request, pk, plan_id):
    plan = _plan(pk, plan_id)
    form = MaterialCasaDentalForm(request.POST, plan=plan, prefix="material")
    if form.is_valid():
        material = form.save(commit=False)
        material.creado_por = request.user
        material.save()
        messages.success(request, f"Material agregado a {material.item}: {material.monto:.2f}. "
                                  "Ya se suma a lo que paga el paciente.")
    else:
        errores = [f"{form.fields[c].label if c in form.fields else ''}: {' '.join(e)}".lstrip(": ")
                   for c, e in form.errors.items()]
        messages.error(request, "No se agregó el material. " + " ".join(errores))
    return redirect(reverse("clinica:plan", args=[pk, plan.pk]) + "#tratamientos")


@solo_odontologo
@require_POST
def material_anular(request, pk, plan_id, material_id):
    material = get_object_or_404(MaterialCasaDental, pk=material_id, item__plan_id=plan_id, item__plan__paciente_id=pk)
    return _anular(request, material, reverse("clinica:plan", args=[pk, plan_id]) + "#tratamientos")


@solo_odontologo
@require_POST
def plan_editar(request, pk, plan_id):
    plan = _plan(pk, plan_id)
    form = PlanForm(request.POST, instance=plan, prefix="plan")
    if form.is_valid():
        form.save()
        messages.success(request, "Plan actualizado.")
    else:
        messages.error(request, "Revisa los datos del plan.")
    return redirect("clinica:plan", pk, plan.pk)


@solo_odontologo
@require_POST
def plan_estado(request, pk, plan_id):
    plan = _plan(pk, plan_id)
    nuevo = request.POST.get("estado")
    if nuevo not in TRANSICIONES.get(plan.estado, []):
        messages.error(request, "Ese cambio de estado no es posible.")
    else:
        if nuevo == EstadoPlan.EN_CURSO and not plan.items_vigentes().filter(estado=EstadoItem.REALIZADO).exists():
            nuevo = EstadoPlan.ACEPTADO
        plan.cambiar_estado(nuevo)
        messages.success(request, f"Plan: {plan.get_estado_display().lower()}.")
    return redirect("clinica:plan", pk, plan.pk)


@solo_odontologo
@require_POST
def plan_descuento(request, pk, plan_id):
    plan = _plan(pk, plan_id)
    form = DescuentoPlanForm(request.POST, plan=plan)
    if not plan.editable:
        messages.error(request, "El plan está cerrado.")
    elif form.is_valid():
        n = form.aplicar()
        messages.success(request, f"Descuento aplicado a {n} ítem{'s' if n != 1 else ''} pendiente{'s' if n != 1 else ''}.")
    else:
        messages.error(request, " ".join(form.non_field_errors()) or "Revisa el descuento.")
    return redirect("clinica:plan", pk, plan.pk)


@solo_odontologo
@require_POST
def item_control(request, pk, plan_id, item_id):
    """Cambia el control de un tratamiento todavía pendiente (cantidad vacía = sin control)."""
    item = get_object_or_404(ItemPlan.objects.vigentes(), pk=item_id, plan_id=plan_id, plan__paciente_id=pk)
    valor = request.POST.get("control_cantidad", "").strip()
    unidad = request.POST.get("control_unidad", Unidad.MESES)
    if item.estado != EstadoItem.PENDIENTE:
        messages.error(request, "Ese tratamiento ya se realizó: cambia el control desde la lista de Controles.")
    elif unidad not in Unidad.values or (valor and not (valor.isdigit() and 1 <= int(valor) <= 365)):
        messages.error(request, "Indica cada cuánto es el control (un número y días, semanas, meses o años) "
                                "o deja el número vacío para no programarlo.")
    else:
        item.control_cantidad = int(valor) if valor else 0
        item.control_unidad = unidad
        item.save(update_fields=["control_cantidad", "control_unidad"])
        messages.success(request, f"{item}: " + (f"control a los {item.control_texto}." if valor else "sin control."))
    return redirect(f"{reverse('clinica:plan', args=[pk, plan_id])}#tratamientos")


@solo_odontologo
@require_POST
def item_anular(request, pk, plan_id, item_id):
    item = get_object_or_404(ItemPlan, pk=item_id, plan_id=plan_id, plan__paciente_id=pk)
    return _anular(request, item, reverse("clinica:plan", args=[pk, plan_id]))


@cualquier_rol
def presupuesto_pdf(request, pk, plan_id, formato):
    plan = _plan(pk, plan_id)
    if formato not in presupuesto.FORMATOS:
        formato = "detallado"
    registrar_acceso(request, plan.paciente, f"presupuesto {plan.pk} ({formato})")
    contenido = presupuesto.generar(plan, formato)
    nombre = f"presupuesto-{plan.pk}-{slugify(plan.paciente.nombre_completo)}-{formato}.pdf"
    respuesta = HttpResponse(contenido, content_type="application/pdf")
    disposicion = "attachment" if request.GET.get("descargar") else "inline"
    respuesta["Content-Disposition"] = f'{disposicion}; filename="{nombre}"'
    respuesta["Cache-Control"] = "private, no-store"
    return respuesta


@cualquier_rol
def prestaciones(request):
    """Lista de precios de tratamientos. Todos la ven; solo el administrador la edita."""
    puede_editar = request.user.is_superuser
    ver_inactivas = puede_editar and request.GET.get("inactivas") == "1"
    lista = Prestacion.objects.all() if ver_inactivas else Prestacion.objects.filter(activo=True)
    return render(request, "clinica/prestaciones.html", {
        "prestaciones": lista.order_by("categoria", "nombre"),
        "puede_editar": puede_editar,
        "ver_inactivas": ver_inactivas,
        "n_inactivas": Prestacion.objects.filter(activo=False).count() if puede_editar else 0,
    })


@solo_administrador
@require_POST
def prestaciones_precios(request):
    """Guarda de una vez los precios cambiados en la tabla."""
    cambiados, errores = 0, []
    for p in Prestacion.objects.all():
        valor = request.POST.get(f"precio_{p.pk}")
        if valor is None:
            continue
        try:
            nuevo = Decimal(valor.strip().replace(",", "."))
        except InvalidOperation:
            errores.append(p.nombre)
            continue
        if nuevo < 0 or nuevo.as_tuple().exponent < -2 or nuevo >= Decimal("1e10"):
            errores.append(p.nombre)
            continue
        if nuevo != p.precio:
            p.precio = nuevo
            p.save(update_fields=["precio"])
            cambiados += 1
    if errores:
        messages.error(request, "Precio inválido en: " + ", ".join(errores) + ". Esos no se guardaron.")
    if cambiados:
        messages.success(request, f"{cambiados} precio{'s' if cambiados != 1 else ''} actualizado{'s' if cambiados != 1 else ''}. "
                                  "Los planes ya hechos conservan su precio.")
    elif not errores:
        messages.info(request, "No hubo cambios.")
    destino = reverse("clinica:prestaciones")
    if request.POST.get("inactivas") == "1":
        destino += "?inactivas=1"
    return redirect(destino)


@solo_administrador
def prestacion_editar(request, prestacion_id=None):
    prestacion = get_object_or_404(Prestacion, pk=prestacion_id) if prestacion_id else None
    form = PrestacionForm(request.POST or None, instance=prestacion)
    if request.method == "POST" and form.is_valid():
        nueva = form.save(commit=False)
        if not nueva.pk:
            nueva.creado_por = request.user
        nueva.save()
        messages.success(request, f"«{nueva.nombre}» guardada.")
        return redirect("clinica:prestaciones")
    return render(request, "clinica/prestacion_form.html", {
        "form": form, "prestacion": prestacion,
        "n_items": prestacion.items.count() if prestacion else 0,
    })
