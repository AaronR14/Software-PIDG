"""Gastos del consultorio. La lista y el resumen son del administrador.

Recepción puede anotar un gasto (sobre todo lo que se paga con el efectivo de la
caja del día, para que el cierre cuadre) y ver los de la caja del día.
"""

import csv
from datetime import timedelta
from decimal import ROUND_HALF_UP, Decimal

from django.contrib import messages
from django.core.exceptions import PermissionDenied, ValidationError
from django.db.models import Count, Sum
from django.http import FileResponse, Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from apps.caja import liquidacion as liquidacion_calc
from apps.caja import tasa_bcv
from apps.caja.models import CENT, MedioPago
from apps.cuentas.models import Rol
from apps.cuentas.permisos import rol_requerido, solo_administrador
from apps.inventario.models import Movimiento, TipoMovimiento

from .forms import CategoriaForm, GastoForm
from .models import CATEGORIA_INSUMOS, CategoriaGasto, Gasto

CERO = Decimal("0")
admin_o_recepcion = rol_requerido(Rol.RECEPCION)


def _fecha(texto, defecto):
    from datetime import date
    try:
        return date.fromisoformat(texto) if texto else defecto
    except ValueError:
        return defecto


def _atajos(hoy):
    primero = hoy.replace(day=1)
    fin_pasado = primero - timedelta(days=1)
    lunes = hoy - timedelta(days=hoy.weekday())
    return [
        ("Este mes", primero, hoy),
        ("Mes pasado", fin_pasado.replace(day=1), fin_pasado),
        ("Esta semana", lunes, hoy),
        ("Este año", hoy.replace(month=1, day=1), hoy),
    ]


def resultado_del_periodo(desde, hasta, total_gastos):
    """Lo cobrado, lo que es de los odontólogos, lo que queda para la clínica y lo que queda tras los gastos."""
    pagos = liquidacion_calc.pagos_del_periodo(desde, hasta)
    materiales = liquidacion_calc.materiales_del_periodo(desde, hasta)
    _, sin_asignar, total = liquidacion_calc.liquidar(pagos, materiales)
    clinica = total["clinica"] + sin_asignar["cobrado"]  # lo cobrado sin odontólogo queda entero en la clínica
    return {
        "cobrado": total["cobrado"] + sin_asignar["cobrado"],
        "casa_dental": total["casa_dental"],
        "odontologos": total["odontologo_parte"],
        "clinica": clinica,
        "sin_asignar": sin_asignar["cobrado"],
        "gastos": total_gastos,
        "queda": clinica - total_gastos,
    }


@solo_administrador
def lista(request):
    hoy = timezone.localdate()
    atajos = _atajos(hoy)
    desde = _fecha(request.GET.get("desde"), atajos[0][1])
    hasta = _fecha(request.GET.get("hasta"), hoy)
    if hasta < desde:
        desde, hasta = hasta, desde
    categoria = request.GET.get("categoria") or ""
    del_periodo = Gasto.objects.filter(fecha__gte=desde, fecha__lte=hasta)
    vigentes = del_periodo.filter(anulado=False)
    filtrados = del_periodo
    if categoria.isdigit():
        filtrados = filtrados.filter(categoria_id=int(categoria))
    filtrados = filtrados.select_related("categoria", "creado_por", "movimiento__material")

    if request.GET.get("formato") == "csv":
        return _csv(filtrados.filter(anulado=False).order_by("fecha", "id"), desde, hasta)

    totales = vigentes.aggregate(usd=Sum("monto"), bs=Sum("monto_bs"), n=Count("id"))
    total = totales["usd"] or CERO
    por_categoria = list(vigentes.values("categoria", "categoria__nombre").annotate(
        usd=Sum("monto"), n=Count("id")).order_by("-usd"))
    for c in por_categoria:
        c["pct"] = (c["usd"] * 100 / total).quantize(Decimal("1"), ROUND_HALF_UP) if total else 0

    return render(request, "gastos/lista.html", {
        "desde": desde, "hasta": hasta, "gastos": filtrados, "categoria": categoria,
        "categorias": CategoriaGasto.objects.all(), "total": total, "total_bs": totales["bs"] or CERO,
        "n": totales["n"], "por_categoria": por_categoria,
        "resultado": resultado_del_periodo(desde, hasta, total),
        "atajos": [(n, d, h, d == desde and h == hasta) for n, d, h in atajos],
    })


def _csv(gastos, desde, hasta):
    resp = HttpResponse(content_type="text/csv; charset=utf-8")
    resp["Content-Disposition"] = f'attachment; filename="gastos-{desde}-a-{hasta}.csv"'
    resp.write("﻿")
    w = csv.writer(resp, delimiter=";")
    w.writerow(["Fecha", "Categoría", "Qué se pagó", "A quién", "Cómo se pagó", "Referencia", "Bs", "Tasa",
                "USD", "De la caja"])
    coma = lambda v: "" if v is None else str(v).replace(".", ",")  # noqa: E731
    for g in gastos:
        w.writerow([g.fecha.strftime("%d/%m/%Y"), g.categoria.nombre, g.descripcion, g.proveedor,
                    g.get_medio_display(), g.referencia, coma(g.monto_bs), coma(g.tasa), coma(g.monto),
                    "Sí" if g.de_caja else ""])
    return resp


def _tasa_propuesta(fecha):
    t = tasa_bcv.vigente(fecha)
    return t.para_cobrar if t else None


@admin_o_recepcion
def nuevo(request):
    hoy = timezone.localdate()
    movimiento = None
    mov_id = request.GET.get("movimiento") or request.POST.get("movimiento")
    if mov_id and mov_id.isdigit():
        movimiento = Movimiento.objects.vigentes().filter(
            pk=int(mov_id), tipo=TipoMovimiento.ENTRADA, gasto__isnull=True).select_related("material").first()
    fecha = _fecha(request.GET.get("fecha"), hoy)
    inicial = {"fecha": fecha, "tasa": _tasa_propuesta(fecha)}
    if request.GET.get("de_caja"):
        inicial["de_caja"] = True
    if movimiento:
        m = movimiento.material
        inicial.update({
            "fecha": movimiento.fecha, "descripcion": f"{m.nombre} × {movimiento.cantidad.normalize():f} {m.unidad}",
            "proveedor": m.proveedor, "categoria": CategoriaGasto.objects.filter(nombre=CATEGORIA_INSUMOS).first(),
        })
        if movimiento.costo:
            inicial["monto"] = (movimiento.costo * movimiento.cantidad).quantize(CENT)
    form = GastoForm(request.POST or None, request.FILES or None, initial=inicial)
    if request.method == "POST" and form.is_valid():
        gasto = form.save(commit=False)
        gasto.creado_por = request.user
        gasto.movimiento = movimiento
        try:
            gasto.save()
        except ValidationError as e:
            form.add_error(None, " ".join(e.messages))
        else:
            messages.success(request, f"Gasto anotado: {gasto.descripcion} ({gasto.monto} {gasto_moneda()}).")
            if request.POST.get("otro"):
                return redirect(reverse("gastos:nuevo") + f"?fecha={gasto.fecha.isoformat()}")
            if not request.user.is_superuser:
                return redirect(f"{reverse('caja:dia')}?fecha={gasto.fecha.isoformat()}")
            return redirect("gastos:lista")
    proveedores = (Gasto.objects.exclude(proveedor="").order_by().values_list("proveedor", flat=True).distinct())
    return render(request, "gastos/form.html", {
        "form": form, "movimiento": movimiento, "proveedores": sorted(set(proveedores))[:200],
        "medios_en_bs": form.medios_en_bs,
        "medios_efectivo": [MedioPago.EFECTIVO.value, MedioPago.EFECTIVO_BS.value],
    })


def gasto_moneda():
    from django.conf import settings
    return settings.CONSULTORIO_MONEDA


def _puede_ver(usuario, gasto):
    return usuario.is_superuser or (usuario.rol == Rol.RECEPCION and gasto.de_caja)


@admin_o_recepcion
def detalle(request, pk):
    gasto = get_object_or_404(Gasto.objects.select_related("categoria", "creado_por", "anulado_por",
                                                           "movimiento__material"), pk=pk)
    if not _puede_ver(request.user, gasto):
        raise PermissionDenied
    return render(request, "gastos/detalle.html", {"gasto": gasto})


@admin_o_recepcion
def comprobante(request, pk):
    gasto = get_object_or_404(Gasto, pk=pk)
    if not _puede_ver(request.user, gasto) or not gasto.comprobante:
        raise Http404
    return FileResponse(gasto.comprobante.open("rb"), filename=gasto.comprobante.name.rsplit("/", 1)[-1])


@admin_o_recepcion
@require_POST
def anular(request, pk):
    gasto = get_object_or_404(Gasto, pk=pk)
    if not _puede_ver(request.user, gasto):
        raise PermissionDenied
    try:
        gasto.anular(request.user, request.POST.get("motivo"))
        messages.success(request, "Gasto anulado. Queda en el historial.")
    except ValidationError as e:
        messages.error(request, " ".join(e.messages))
    return redirect("gastos:detalle", pk=pk)


@solo_administrador
def categorias(request):
    form = CategoriaForm(request.POST or None)
    if request.method == "POST":
        if request.POST.get("alternar"):
            c = get_object_or_404(CategoriaGasto, pk=request.POST["alternar"])
            c.activa = not c.activa
            c.save(update_fields=["activa"])
            messages.success(request, f"«{c}» {'vuelve a aparecer' if c.activa else 'ya no aparece'} al anotar gastos.")
            return redirect("gastos:categorias")
        if form.is_valid():
            form.save()
            messages.success(request, f"Categoría «{form.instance}» agregada.")
            return redirect("gastos:categorias")
    filas = CategoriaGasto.objects.annotate(n=Count("gastos")).order_by("-activa", "nombre")
    return render(request, "gastos/categorias.html", {"form": form, "filas": filas})
