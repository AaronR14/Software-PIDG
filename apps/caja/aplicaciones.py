"""Qué tratamientos paga cada cobro y cuánto saldo a favor le queda al paciente.

Reglas:
- Al cobrar se eligen los tratamientos que se pagan; a cada uno se le aplica,
  como mucho, lo que le falta. Lo que sobra del pago queda como saldo a favor.
- Si lo aplicado a un tratamiento es menos que su total, es un abono: el
  tratamiento no se marca pagado hasta completar su total.
- Lo aplicado cubre primero los materiales de casa dental del tratamiento; por
  eso «material pagado» se cumple antes de que el tratamiento esté completo.
- El saldo a favor se usa del pago más antiguo al más nuevo.
- La liquidación no cambia: sigue contando cada pago por su fecha y odontólogo.
"""

from collections import defaultdict
from decimal import Decimal

from django.db import transaction
from django.db.models import Sum

from .models import AplicacionPago, Pago

CERO = Decimal("0")


def _vigentes():
    return AplicacionPago.objects.filter(pago__anulado=False, item__anulado=False)


def pagado_por_item(items):
    """{item_id: lo aplicado (sin pasar de su total)} para los ítems dados."""
    items = list(items)
    sumas = dict(_vigentes().filter(item__in=[i.pk for i in items]).order_by().values("item")
                 .annotate(s=Sum("monto")).values_list("item", "s"))
    return {i.pk: min(sumas.get(i.pk) or CERO, i.total) for i in items}


def anotar(items):
    """Pone en cada ítem `pagado`, `por_pagar`, `estado_pago` y `materiales_pagados`."""
    items = list(items)
    pagado = pagado_por_item(items)
    for i in items:
        i.pagado = pagado[i.pk]
        i.por_pagar = i.total - i.pagado
        if i.total and i.por_pagar <= 0:
            i.estado_pago = "pagado"
        elif i.pagado > 0:
            i.estado_pago = "abonado"
        else:
            i.estado_pago = "sin_pagar"
        i.materiales_pagados = bool(i.monto_materiales) and i.pagado >= i.monto_materiales
    return items


def disponible_por_pago(paciente):
    """[(pago, lo que le queda sin aplicar)] de los pagos vigentes, del más antiguo al más nuevo."""
    pagos = list(Pago.objects.vigentes().filter(paciente=paciente).order_by("fecha", "id"))
    usado = dict(_vigentes().filter(pago__in=pagos).order_by().values("pago")
                 .annotate(s=Sum("monto")).values_list("pago", "s"))
    return [(p, p.monto - (usado.get(p.pk) or CERO)) for p in pagos if p.monto - (usado.get(p.pk) or CERO) > 0]


def saldo_a_favor(paciente):
    """Dinero pagado que todavía no se aplicó a ningún tratamiento."""
    return sum((r for _, r in disponible_por_pago(paciente)), CERO)


def items_cobrables(paciente):
    """Tratamientos vigentes del paciente (planes no descartados) a los que les falta pagar algo."""
    from apps.clinica.models import EstadoPlan, ItemPlan

    items = ItemPlan.objects.vigentes().filter(plan__paciente=paciente).exclude(
        plan__estado=EstadoPlan.NO_ACEPTADO).select_related("prestacion", "plan", "evolucion__profesional")
    return [i for i in anotar(items) if i.por_pagar > 0]


@transaction.atomic
def aplicar(paciente, montos, usuario, pago=None, usar_saldo=False):
    """Paga los tratamientos de `montos` ({item: monto}).

    Con `usar_saldo` se usa primero lo que quedó sin aplicar de pagos
    anteriores, del más antiguo al más nuevo; lo que falte sale de `pago`
    (el cobro que se está registrando). Si no alcanza, lanza ValueError.
    """
    fuentes = []
    if usar_saldo:
        fuentes = [[p, r] for p, r in disponible_por_pago(paciente) if pago is None or p.pk != pago.pk]
    if pago is not None:
        fuentes.append([pago, pago.monto])
    for item, monto in montos.items():
        falta = monto
        for f in fuentes:
            usar = min(f[1], falta)
            if usar <= 0:
                continue
            AplicacionPago.objects.create(
                pago=f[0], item=item, monto=usar, creado_por=usuario,
                junto_con=pago if pago is not None and f[0] is not pago else None,
            )
            f[1] -= usar
            falta -= usar
        if falta > 0:
            raise ValueError("El dinero no alcanza para lo que se quiere aplicar.")


def aplicaciones_de_recibo(pago):
    """Lo que paga este recibo: lo suyo y el saldo a favor que se usó en él, por tratamiento."""
    filas = defaultdict(lambda: {"propio": CERO, "saldo": CERO})
    for a in pago.aplicaciones.select_related("item__prestacion", "item__plan").filter(item__anulado=False):
        filas[a.item]["propio"] += a.monto
    for a in pago.saldo_aplicado.select_related("item__prestacion", "item__plan").filter(
            item__anulado=False, pago__anulado=False):
        filas[a.item]["saldo"] += a.monto
    items = anotar(filas.keys())
    return [{"item": i, "propio": filas[i]["propio"], "saldo": filas[i]["saldo"],
             "aplicado": filas[i]["propio"] + filas[i]["saldo"]} for i in items]


def sin_aplicar(pago):
    usado = _vigentes().filter(pago=pago).aggregate(s=Sum("monto"))["s"] or CERO
    return pago.monto - usado
