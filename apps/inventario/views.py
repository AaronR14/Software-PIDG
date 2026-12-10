"""Inventario: lo usan odontólogos, la asistente y el administrador.

El aviso es automático: el menú muestra cuántos materiales llegaron al mínimo
o están por vencer, y «Lista de compras» los junta por proveedor.
"""

from decimal import Decimal
from urllib.parse import urlencode

from django.contrib import messages
from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.db.models import DecimalField, ExpressionWrapper, F, Q, Sum
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from apps.cuentas.models import Rol
from apps.cuentas.permisos import cualquier_rol

from .forms import AjusteForm, EntradaForm, MaterialForm, SalidaForm
from .models import Material, Movimiento, TipoMovimiento

UNIDADES = ["unidad", "caja", "paquete", "carpule", "jeringa", "frasco", "rollo", "par", "kit", "sobre"]

VISTAS = [
    ("todos", "Todos"),
    ("comprar", "Hay que comprar"),
    ("vencer", "Por vencer"),
    ("inactivos", "Ya no se usan"),
]


def puede_anotar_gasto(usuario):
    return usuario.is_superuser or usuario.rol == Rol.RECEPCION


def _datalists():
    activos = Material.objects.exclude(categoria="").order_by().values_list("categoria", flat=True).distinct()
    proveedores = Material.objects.exclude(proveedor="").order_by().values_list("proveedor", flat=True).distinct()
    return {"categorias": sorted(set(activos)), "proveedores": sorted(set(proveedores)), "unidades": UNIDADES}


@cualquier_rol
def lista(request):
    ver = request.GET.get("ver") or "todos"
    if ver not in dict(VISTAS):
        ver = "todos"
    q = (request.GET.get("q") or "").strip()
    categoria = request.GET.get("categoria") or ""
    base = Material.objects.all()
    conteos = {"comprar": base.bajo_minimo().count(), "vencer": base.por_vencer().count()}
    if ver == "comprar":
        materiales = base.bajo_minimo()
    elif ver == "vencer":
        materiales = base.por_vencer().order_by("vence")
    elif ver == "inactivos":
        materiales = base.filter(activo=False)
    else:
        materiales = base.activos()
    if q:
        materiales = materiales.filter(Q(nombre__icontains=q) | Q(proveedor__icontains=q) | Q(categoria__icontains=q))
    if categoria:
        materiales = materiales.filter(categoria=categoria)

    valor = base.activos().filter(costo__isnull=False, existencia__gt=0).aggregate(
        v=Sum(ExpressionWrapper(F("existencia") * F("costo"), output_field=DecimalField())))["v"] or Decimal("0")
    pagina = Paginator(materiales, 100).get_page(request.GET.get("pagina"))
    filtros = urlencode({k: v for k, v in {"q": q, "categoria": categoria}.items() if v})
    return render(request, "inventario/lista.html", {
        "pagina": pagina, "ver": ver, "vistas": VISTAS, "q": q, "categoria": categoria,
        "conteos": conteos, "n_activos": base.activos().count(), "valor": valor,
        "filtros": filtros, "hoy": timezone.localdate(), **_datalists(),
    })


@cualquier_rol
def comprar(request):
    """Lista de compras: lo que llegó al mínimo, por proveedor, para imprimir o mandar."""
    grupos = {}
    for m in Material.objects.bajo_minimo().order_by("proveedor", "nombre"):
        grupos.setdefault(m.proveedor or "Sin proveedor anotado", []).append(m)
    vencer = Material.objects.por_vencer().order_by("vence")
    return render(request, "inventario/comprar.html", {
        "grupos": sorted(grupos.items(), key=lambda g: (g[0] == "Sin proveedor anotado", g[0].lower())),
        "vencer": vencer, "hoy": timezone.localdate(),
    })


@cualquier_rol
def material_nuevo(request):
    form = MaterialForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        material = form.save(commit=False)
        material.creado_por = request.user
        material.save()
        inicial = form.cleaned_data.get("existencia_inicial")
        if inicial:
            Movimiento.objects.create(material=material, tipo=TipoMovimiento.AJUSTE, cantidad=inicial,
                                      nota="Existencia inicial", creado_por=request.user)
        messages.success(request, f"«{material}» agregado al inventario.")
        return redirect("inventario:lista")
    return render(request, "inventario/material_form.html", {"form": form, **_datalists()})


@cualquier_rol
def material_editar(request, pk):
    material = get_object_or_404(Material, pk=pk)
    form = MaterialForm(request.POST or None, instance=material)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, f"«{material}» guardado.")
        return redirect("inventario:material", pk=material.pk)
    return render(request, "inventario/material_form.html", {"form": form, "material": material, **_datalists()})


@cualquier_rol
def material(request, pk):
    material = get_object_or_404(Material, pk=pk)
    movimientos = material.movimientos.select_related("creado_por", "usado_por", "anulado_por").prefetch_related(
        "gasto")
    pagina = Paginator(movimientos, 50).get_page(request.GET.get("pagina"))
    return render(request, "inventario/material.html", {
        "material": material, "pagina": pagina, "puede_gasto": puede_anotar_gasto(request.user),
    })


FORMULARIOS = {
    TipoMovimiento.ENTRADA: (EntradaForm, "Entrada de"),
    TipoMovimiento.SALIDA: (SalidaForm, "Salida de"),
    TipoMovimiento.AJUSTE: (AjusteForm, "Ajustar existencia de"),
}


@cualquier_rol
def movimiento_nuevo(request, pk, tipo):
    material = get_object_or_404(Material, pk=pk)
    if tipo not in FORMULARIOS:
        return redirect("inventario:material", pk=pk)
    clase, titulo = FORMULARIOS[tipo]
    kwargs = {"puede_gasto": puede_anotar_gasto(request.user)} if tipo == TipoMovimiento.ENTRADA else {}
    hoy = timezone.localdate()
    inicial = {"fecha": hoy}
    if tipo == TipoMovimiento.ENTRADA and material.costo is not None:
        inicial["costo"] = material.costo
    if tipo == TipoMovimiento.SALIDA and request.user.rol == Rol.ODONTOLOGO:
        inicial["usado_por"] = request.user
    form = clase(request.POST or None, initial=inicial, **kwargs)
    if request.method == "POST" and form.is_valid():
        d = form.cleaned_data
        mov = Movimiento(material=material, tipo=tipo, nota=d.get("nota", ""), creado_por=request.user,
                         fecha=d.get("fecha") or hoy)
        if tipo == TipoMovimiento.ENTRADA:
            mov.cantidad, mov.costo, mov.vence = d["cantidad"], d["costo"], d["vence"]
        elif tipo == TipoMovimiento.SALIDA:
            mov.cantidad, mov.usado_por = -d["cantidad"], d["usado_por"]
        else:
            mov.cantidad = d["conteo"] - material.existencia
        if tipo == TipoMovimiento.AJUSTE and mov.cantidad == 0:
            messages.info(request, "La existencia ya era esa: no hubo que ajustar nada.")
            return redirect("inventario:material", pk=pk)
        try:
            mov.save()
        except ValidationError as e:
            form.add_error(None, " ".join(e.messages))
        else:
            material.refresh_from_db()
            texto = f"{material}: quedan {material.existencia.normalize():f} {material.unidad}."
            if material.bajo_minimo:
                messages.warning(request, texto + " Llegó al mínimo: aparece en la lista de compras.")
            else:
                messages.success(request, texto)
            if d.get("anotar_gasto"):
                return redirect(f"{reverse('gastos:nuevo')}?movimiento={mov.pk}")
            return redirect("inventario:material", pk=pk)
    return render(request, "inventario/movimiento_form.html", {
        "form": form, "material": material, "tipo": tipo, "titulo": titulo,
    })


@cualquier_rol
@require_POST
def salida_rapida(request, pk):
    """Desde la lista: restar lo que se usó sin abrir otra página."""
    material = get_object_or_404(Material, pk=pk)
    form = SalidaForm({"cantidad": request.POST.get("cantidad"), "fecha": timezone.localdate()})
    if not form.is_valid():
        messages.error(request, f"{material}: escribe cuánto se usó.")
    else:
        try:
            Movimiento.objects.create(
                material=material, tipo=TipoMovimiento.SALIDA, cantidad=-form.cleaned_data["cantidad"],
                usado_por=request.user if request.user.rol == Rol.ODONTOLOGO else None, creado_por=request.user)
        except ValidationError as e:
            messages.error(request, " ".join(e.messages))
        else:
            material.refresh_from_db()
            texto = f"{material}: quedan {material.existencia.normalize():f} {material.unidad}."
            (messages.warning if material.bajo_minimo else messages.success)(
                request, texto + (" Llegó al mínimo: aparece en la lista de compras." if material.bajo_minimo else ""))
    destino = request.POST.get("volver") or ""
    return redirect(reverse("inventario:lista") + (f"?{destino}" if destino and "//" not in destino else ""))


@cualquier_rol
@require_POST
def movimiento_anular(request, pk):
    mov = get_object_or_404(Movimiento, pk=pk)
    try:
        mov.anular(request.user, request.POST.get("motivo"))
        messages.success(request, "Movimiento anulado. La existencia se recalculó.")
    except ValidationError as e:
        messages.error(request, " ".join(e.messages))
    return redirect("inventario:material", pk=mov.material_id)
