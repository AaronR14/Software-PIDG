"""Cobros, recibos y caja del día. Recepción y odontólogos pueden cobrar."""

from datetime import date, timedelta
from decimal import Decimal

from django.contrib import messages
from django.core.exceptions import ValidationError
from django.db import transaction
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from apps.agenda.models import Cita, EstadoCita
from apps.clinica.models import EstadoItem, Evolucion, ItemPlan
from apps.clinica.presupuesto import dinero
from apps.cuentas.models import Rol, Usuario
from apps.cuentas.permisos import cualquier_rol, solo_administrador
from apps.pacientes.consultas import anotar_saldo
from apps.pacientes.models import Paciente

from . import liquidacion as liquidacion_calc
from . import recibo
from .forms import CierreForm, PagoForm
from .models import MEDIOS_EN_BS, CierreCaja, Pago
from .resumen import pagos_del_dia, rango_del_dia, resumen_del_dia, resumen_para_guardar


def _dia(request):
    texto = request.GET.get("fecha") or request.POST.get("fecha")
    try:
        return date.fromisoformat(texto) if texto else timezone.localdate()
    except ValueError:
        return timezone.localdate()


def _url_dia(dia):
    return f"{reverse('caja:dia')}?fecha={dia.isoformat()}"


# ------------------------------------------------------------- caja del día


@cualquier_rol
def dia(request):
    dia = _dia(request)
    hoy = timezone.localdate()
    pagos = pagos_del_dia(dia)
    cierre = CierreCaja.objects.vigentes().filter(fecha=dia).select_related("creado_por").first()
    resumen = resumen_del_dia(dia)
    inicio, fin = rango_del_dia(dia)

    # Pacientes que vinieron ese día (cita no cancelada o sesión registrada), para cobrarles.
    ids = set(
        Cita.objects.filter(inicio__gte=inicio, inicio__lt=fin)
        .exclude(estado__in=[EstadoCita.CANCELADA, EstadoCita.NO_ASISTIO]).values_list("paciente", flat=True)
    ) | set(
        Evolucion.objects.vigentes().filter(fecha__gte=inicio, fecha__lt=fin).values_list("paciente", flat=True)
    )
    del_dia = anotar_saldo(Paciente.objects.filter(pk__in=ids)).order_by("apellidos", "nombres")
    con_deuda = anotar_saldo(Paciente.objects.filter(activo=True)).filter(saldo_db__gt=0).order_by("-saldo_db")

    return render(request, "caja/dia.html", {
        "dia": dia,
        "es_hoy": dia == hoy,
        "anterior": dia.fromordinal(dia.toordinal() - 1),
        "siguiente": dia.fromordinal(dia.toordinal() + 1) if dia < hoy else None,
        "pagos": pagos,
        "resumen": resumen,
        "cierre": cierre,
        "cierres_anulados": CierreCaja.objects.anulados().filter(fecha=dia).select_related("anulado_por"),
        "form_cierre": CierreForm(),
        "del_dia": del_dia,
        "con_deuda": con_deuda[:30],
        "n_con_deuda": con_deuda.count(),
        "deuda_total": sum((p.saldo_db for p in con_deuda), Decimal("0")),
    })


@cualquier_rol
@require_POST
def cerrar(request):
    dia = _dia(request)
    if dia > timezone.localdate():
        messages.error(request, "No se puede cerrar la caja de un día que no ha llegado.")
        return redirect(_url_dia(dia))
    form = CierreForm(request.POST)
    if not form.is_valid():
        messages.error(request, "Revisa el efectivo contado: " + "; ".join(
            f"{form.fields[c].label}: {' '.join(e)}" for c, e in form.errors.items() if c in form.fields
        ))
        return redirect(_url_dia(dia))
    cierre = form.save(commit=False)
    cierre.fecha = dia
    cierre.creado_por = request.user
    cierre.resumen = resumen_para_guardar(resumen_del_dia(dia))
    try:
        with transaction.atomic():
            cierre.save()
    except ValidationError as e:
        messages.error(request, " ".join(e.messages))
        return redirect(_url_dia(dia))
    dif = []
    if cierre.diferencia_usd:
        dif.append(("+" if cierre.diferencia_usd > 0 else "") + dinero(cierre.diferencia_usd))
    if cierre.diferencia_bs:
        dif.append(("+" if cierre.diferencia_bs > 0 else "") + recibo.bolivares(cierre.diferencia_bs))
    if dif:
        messages.warning(request, "Caja cerrada con diferencia en efectivo: " + ", ".join(dif) + ".")
    else:
        messages.success(request, "Caja cerrada. El efectivo cuadra.")
    return redirect(_url_dia(dia))


@cualquier_rol
@require_POST
def reabrir(request, pk):
    cierre = get_object_or_404(CierreCaja, pk=pk)
    try:
        cierre.anular(request.user, request.POST.get("motivo"))
        messages.success(request, "Caja reabierta. El cierre anterior queda en el historial.")
    except ValidationError as e:
        messages.error(request, " ".join(e.messages))
    return redirect(_url_dia(cierre.fecha))


# ------------------------------------------------------ cuenta del paciente


def _odontologo_sugerido(paciente, usuario):
    """Quién atendió hoy al paciente; si no, el del plan en curso; si no, quien cobra si es odontólogo."""
    inicio, fin = rango_del_dia(timezone.localdate())
    evo = paciente.evoluciones.vigentes().filter(fecha__gte=inicio, fecha__lt=fin).order_by("-fecha").first()
    if evo:
        return evo.profesional_id
    cita = paciente.citas.filter(inicio__gte=inicio, inicio__lt=fin, profesional__isnull=False).exclude(
        estado=EstadoCita.CANCELADA).order_by("-inicio").first()
    if cita:
        return cita.profesional_id
    plan = paciente.planes.filter(profesional__isnull=False).exclude(
        estado__in=["terminado", "no_aceptado"]).order_by("-creado_en").first()
    if plan:
        return plan.profesional_id
    return usuario.pk if usuario.es_odontologo else None


def _plan_sugerido(paciente):
    planes = paciente.planes.filter(estado__in=["aceptado", "en_curso"]).order_by("-creado_en")
    return planes[0].pk if len(planes) == 1 else None


def _ultima_tasa():
    pago = Pago.objects.vigentes().filter(tasa__isnull=False, fecha__date__gte=timezone.localdate()).order_by(
        "-fecha").first()
    return pago.tasa if pago else None


@cualquier_rol
def cuenta(request, pk):
    paciente = get_object_or_404(anotar_saldo(Paciente.objects.all()), pk=pk)
    items = ItemPlan.objects.vigentes().filter(plan__paciente=paciente, estado=EstadoItem.REALIZADO).select_related(
        "prestacion", "evolucion__profesional", "plan")
    pagos = paciente.pagos.select_related("odontologo", "creado_por", "anulado_por", "plan").order_by("fecha")

    movimientos = []
    for it in items:
        fecha = it.evolucion.fecha if it.evolucion_id else it.creado_en
        donde = f" · diente {it.diente}" if it.diente else ""
        if it.monto_materiales:
            donde += f" (incluye {dinero(it.monto_materiales)} de materiales de casa dental)"
        movimientos.append({"fecha": fecha, "tipo": "cargo", "concepto": f"{it.prestacion.nombre}{donde}",
                            "detalle": str(it.evolucion.profesional) if it.evolucion_id else "",
                            "cargo": it.total, "abono": None})
    for p in pagos.filter(anulado=False):
        movimientos.append({"fecha": p.fecha, "tipo": "abono", "concepto": f"Pago · {p.get_medio_display()}",
                            "detalle": f"Recibo {p.numero}", "pago": p, "cargo": None, "abono": p.monto})
    movimientos.sort(key=lambda m: (m["fecha"], m["tipo"] == "abono"))
    saldo = Decimal("0")
    for m in movimientos:
        saldo += (m["cargo"] or 0) - (m["abono"] or 0)
        m["saldo"] = saldo
    movimientos.reverse()

    return render(request, "caja/cuenta.html", {
        "paciente": paciente,
        "movimientos": movimientos,
        "pagos": pagos.reverse(),
        "planes": paciente.planes.exclude(estado="no_aceptado"),
    })


@cualquier_rol
def cobrar(request, pk):
    paciente = get_object_or_404(anotar_saldo(Paciente.objects.all()), pk=pk)
    if request.method == "POST":
        form = PagoForm(request.POST, paciente=paciente)
        if form.is_valid():
            pago = form.save(commit=False)
            pago.paciente = paciente
            pago.creado_por = request.user
            cita_id = request.POST.get("cita")
            if cita_id:
                pago.cita = paciente.citas.filter(pk=cita_id).first()
            try:
                pago.save()
            except ValidationError as e:
                form.add_error(None, e)
            else:
                messages.success(request, f"Pago registrado: recibo {pago.numero}.")
                return redirect("caja:pago", pago.pk)
    else:
        sugerido = request.GET.get("monto")
        if not sugerido and paciente.saldo_db > 0:
            sugerido = paciente.saldo_db
        form = PagoForm(paciente=paciente, initial={
            "odontologo": _odontologo_sugerido(paciente, request.user),
            "plan": _plan_sugerido(paciente),
            "monto": sugerido,
            "tasa": _ultima_tasa(),
        })
    return render(request, "caja/cobrar.html", {
        "paciente": paciente,
        "form": form,
        "medios_en_bs": [m.value for m in MEDIOS_EN_BS],
        "cerrada": CierreCaja.objects.vigentes().filter(fecha=timezone.localdate()).exists(),
        "cita": request.GET.get("cita", ""),
    })


@cualquier_rol
def pago(request, pk):
    pago = get_object_or_404(Pago.objects.select_related("paciente", "odontologo", "creado_por", "plan"), pk=pk)
    paciente = anotar_saldo(Paciente.objects.filter(pk=pago.paciente_id)).get()
    return render(request, "caja/pago.html", {"pago": pago, "paciente": paciente})


@cualquier_rol
def recibo_pdf(request, pk):
    pago = get_object_or_404(Pago.objects.select_related("paciente", "odontologo", "creado_por", "plan"), pk=pk)
    contenido = recibo.generar(pago)
    resp = HttpResponse(contenido, content_type="application/pdf")
    resp["Content-Disposition"] = f'inline; filename="recibo-{pago.numero}.pdf"'
    return resp


@cualquier_rol
@require_POST
def anular(request, pk):
    pago = get_object_or_404(Pago, pk=pk)
    try:
        pago.anular(request.user, request.POST.get("motivo"))
        messages.success(request, f"Recibo {pago.numero} anulado. Sigue visible en el historial.")
    except ValidationError as e:
        messages.error(request, " ".join(e.messages))
    volver = request.POST.get("volver")
    if not url_has_allowed_host_and_scheme(volver, allowed_hosts={request.get_host()}):
        volver = reverse("caja:cuenta", args=[pago.paciente_id])
    return redirect(volver)


# ------------------------------------------------------------- liquidación


def _fecha(texto, defecto):
    try:
        return date.fromisoformat(texto) if texto else defecto
    except ValueError:
        return defecto


def _atajos_periodo(hoy):
    """Rangos frecuentes para la liquidación. La semana va de lunes a domingo."""
    lunes = hoy - timedelta(days=hoy.weekday())
    primero = hoy.replace(day=1)
    fin_mes_pasado = primero - timedelta(days=1)
    return [
        ("Esta semana", lunes, hoy),
        ("Semana pasada", lunes - timedelta(days=7), lunes - timedelta(days=1)),
        ("Este mes", primero, hoy),
        ("Mes pasado", fin_mes_pasado.replace(day=1), fin_mes_pasado),
    ]


@cualquier_rol
def liquidacion(request):
    """Administración ve a todos; cada odontólogo ve solo lo suyo. Por defecto, la semana en curso."""
    hoy = timezone.localdate()
    atajos = _atajos_periodo(hoy)
    desde = _fecha(request.GET.get("desde"), atajos[0][1])
    hasta = _fecha(request.GET.get("hasta"), hoy)
    if hasta < desde:
        desde, hasta = hasta, desde
    ve_todo = request.user.is_superuser or request.user.es_recepcion
    pagos = liquidacion_calc.pagos_del_periodo(desde, hasta)
    materiales = liquidacion_calc.materiales_del_periodo(desde, hasta)
    if not ve_todo:
        pagos = pagos.filter(odontologo=request.user)
        materiales = materiales.filter(odontologo=request.user)
    filas, sin_asignar, total = liquidacion_calc.liquidar(pagos, materiales)

    elegido = None
    detalle, detalle_materiales = [], []
    odo_id = request.GET.get("odontologo")
    if odo_id and odo_id.isdigit():
        for p in pagos.filter(odontologo_id=int(odo_id)):
            pct, clinica, odo = liquidacion_calc.partes(p)
            detalle.append({"pago": p, "pct": pct, "clinica": clinica, "odontologo": odo})
            elegido = p.odontologo
        for m in materiales.filter(odontologo_id=int(odo_id)):
            pct, clinica, odo = liquidacion_calc.partes_material(m)
            detalle_materiales.append({"material": m, "pct": pct, "clinica": clinica, "odontologo": odo})
            elegido = m.odontologo

    if request.GET.get("formato") == "csv":
        return _liquidacion_csv(pagos, materiales, desde, hasta)

    return render(request, "caja/liquidacion.html", {
        "desde": desde, "hasta": hasta, "filas": filas, "sin_asignar": sin_asignar, "total": total,
        "ve_todo": ve_todo, "elegido": elegido, "detalle": detalle, "detalle_materiales": detalle_materiales,
        "atajos": [(n, d, h, d == desde and h == hasta) for n, d, h in atajos],
    })


def _liquidacion_csv(pagos, materiales, desde, hasta):
    import csv

    resp = HttpResponse(content_type="text/csv; charset=utf-8")
    resp["Content-Disposition"] = f'attachment; filename="liquidacion-{desde}-a-{hasta}.csv"'
    resp.write("\ufeff")  # para que Excel lea los acentos
    w = csv.writer(resp, delimiter=";")
    w.writerow(["Fecha", "Tipo", "Recibo", "Paciente", "Odontólogo", "Detalle", "Cobrado USD", "Casa dental USD",
                "% clínica", "Clínica USD", "Odontólogo USD"])
    coma = lambda v: "" if v is None else str(v).replace(".", ",")  # noqa: E731
    for p in pagos:
        pct, clinica, odo = liquidacion_calc.partes(p)
        w.writerow([timezone.localtime(p.fecha).strftime("%d/%m/%Y %H:%M"), "Pago", p.numero, str(p.paciente),
                    str(p.odontologo or "Sin asignar"), p.get_medio_display(), coma(p.monto), "", coma(pct),
                    coma(clinica), coma(odo)])
    for m in materiales:
        pct, clinica, odo = liquidacion_calc.partes_material(m)
        w.writerow([m.fecha.strftime("%d/%m/%Y"), "Casa dental", "", str(m.item.plan.paciente), str(m.odontologo),
                    f"{m.item.prestacion.nombre}: {m.descripcion} ({m.casa_dental})", "", coma(m.monto), coma(pct),
                    coma(-clinica), coma(-odo)])
    return resp


@solo_administrador
def porcentajes(request):
    odontologos = Usuario.objects.filter(rol=Rol.ODONTOLOGO).order_by("-is_active", "first_name", "last_name")
    if request.method == "POST":
        errores, cambios = [], 0
        for u in odontologos:
            texto = (request.POST.get(f"pct_{u.pk}") or "").strip().replace(",", ".")
            try:
                valor = Decimal(texto)
            except Exception:
                errores.append(f"{u}: escribe un número.")
                continue
            if not (0 <= valor <= 100):
                errores.append(f"{u}: debe estar entre 0 y 100.")
                continue
            if valor != u.porcentaje_clinica:
                u.porcentaje_clinica = valor
                u.save(update_fields=["porcentaje_clinica"])
                cambios += 1
        for e in errores:
            messages.error(request, e)
        if not errores:
            messages.success(request, f"Porcentajes guardados ({cambios} cambio{'s' if cambios != 1 else ''}). "
                                      "Se aplican a los cobros desde ahora; los pagos anteriores no cambian.")
            return redirect("caja:liquidacion")
    return render(request, "caja/porcentajes.html", {"odontologos": odontologos})
