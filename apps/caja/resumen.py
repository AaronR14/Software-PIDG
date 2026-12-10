"""Totales de la caja de un día: por medio de pago y por odontólogo."""

from collections import OrderedDict
from datetime import datetime, time, timedelta
from decimal import Decimal

from django.db.models import Count, Sum
from django.utils import timezone

from .models import MEDIOS_EN_BS, MedioPago, Pago

CERO = Decimal("0")


def rango_del_dia(dia):
    inicio = timezone.make_aware(datetime.combine(dia, time.min))
    return inicio, inicio + timedelta(days=1)


def pagos_del_dia(dia):
    inicio, fin = rango_del_dia(dia)
    return Pago.objects.filter(fecha__gte=inicio, fecha__lt=fin).select_related(
        "paciente", "odontologo", "creado_por", "anulado_por", "plan"
    ).order_by("fecha")


def producido_del_dia(dia):
    """Valor de lo realizado en las sesiones del día, por odontólogo (no es dinero cobrado)."""
    from apps.clinica.models import EstadoItem, ItemPlan

    inicio, fin = rango_del_dia(dia)
    items = ItemPlan.objects.vigentes().filter(
        estado=EstadoItem.REALIZADO, evolucion__anulado=False,
        evolucion__fecha__gte=inicio, evolucion__fecha__lt=fin,
    ).select_related("evolucion__profesional")
    por_prof = {}
    for item in items:
        prof = item.evolucion.profesional
        por_prof[prof] = por_prof.get(prof, CERO) + item.total
    return por_prof


def resumen_del_dia(dia):
    # Sin orden: un order_by("fecha") se mete en el GROUP BY y parte los totales por pago.
    vigentes = pagos_del_dia(dia).filter(anulado=False).order_by()

    por_medio = OrderedDict()
    filas = vigentes.values("medio").annotate(usd=Sum("monto"), bs=Sum("monto_bs"), n=Count("id"))
    totales = {f["medio"]: f for f in filas}
    for medio in MedioPago:
        f = totales.get(medio.value)
        if f:
            por_medio[medio.value] = {
                "etiqueta": medio.label, "n": f["n"], "usd": f["usd"] or CERO,
                "bs": (f["bs"] or CERO) if medio in MEDIOS_EN_BS else None,
            }

    producido = producido_del_dia(dia)
    por_odo = {}
    for f in vigentes.values("odontologo").annotate(usd=Sum("monto"), n=Count("id")):
        por_odo[f["odontologo"]] = {"n": f["n"], "cobrado": f["usd"] or CERO}
    from apps.cuentas.models import Usuario

    usuarios = Usuario.objects.in_bulk([k for k in por_odo if k] + [u.pk for u in producido])
    por_odontologo = []
    for pk in set(por_odo) | {u.pk for u in producido}:
        usuario = usuarios.get(pk)
        fila = por_odo.get(pk, {"n": 0, "cobrado": CERO})
        por_odontologo.append({
            "id": pk, "nombre": str(usuario) if usuario else "Sin asignar",
            "n": fila["n"], "cobrado": fila["cobrado"], "producido": producido.get(usuario, CERO),
        })
    por_odontologo.sort(key=lambda f: (f["id"] is None, f["nombre"].lower()))

    total = sum((m["usd"] for m in por_medio.values()), CERO)
    efectivo_usd = por_medio.get(MedioPago.EFECTIVO, {}).get("usd", CERO)
    efectivo_bs = por_medio.get(MedioPago.EFECTIVO_BS, {}).get("bs") or CERO
    salidas = salidas_de_caja(dia)
    return {
        "por_medio": list(por_medio.values()),
        "por_odontologo": por_odontologo,
        "total": total,
        "total_bs": sum((m["bs"] or CERO for m in por_medio.values()), CERO),
        "n": sum(m["n"] for m in por_medio.values()),
        "cobrado_efectivo_usd": efectivo_usd,
        "cobrado_efectivo_bs": efectivo_bs,
        # Gastos pagados con el efectivo de la gaveta: se restan de lo que debe haber al cerrar.
        "salidas_usd": salidas["usd"],
        "salidas_bs": salidas["bs"],
        "n_salidas": salidas["n"],
        "efectivo_usd_esperado": efectivo_usd - salidas["usd"],
        "efectivo_bs_esperado": efectivo_bs - salidas["bs"],
        "total_producido": sum(producido.values(), CERO),
    }


def gastos_de_caja(dia):
    from apps.gastos.models import Gasto

    return Gasto.objects.filter(fecha=dia, de_caja=True).select_related("categoria", "creado_por").order_by("creado_en")


def salidas_de_caja(dia):
    usd = bs = CERO
    n = 0
    for g in gastos_de_caja(dia).filter(anulado=False):
        n += 1
        if g.medio == MedioPago.EFECTIVO_BS:
            bs += g.monto_bs or CERO
        else:
            usd += g.monto or CERO
    return {"usd": usd, "bs": bs, "n": n}


def resumen_para_guardar(resumen):
    """Copia del resumen apta para JSON (decimales como texto)."""

    def conv(v):
        if isinstance(v, Decimal):
            return str(v)
        if isinstance(v, dict):
            return {k: conv(x) for k, x in v.items()}
        if isinstance(v, list):
            return [conv(x) for x in v]
        return v

    return conv(resumen)
