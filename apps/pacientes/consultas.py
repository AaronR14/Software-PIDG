"""Búsqueda de pacientes y saldo calculado en la base de datos.

`anotar_saldo` replica `Paciente.saldo()` (ítems realizados vigentes menos
pagos vigentes) en una sola consulta, para poder listar y filtrar por deuda
sin una consulta por paciente.
"""

import re
from decimal import Decimal

from django.db.models import DecimalField, ExpressionWrapper, F, OuterRef, Q, Subquery, Sum, Value
from django.db.models.functions import Coalesce, Greatest

DINERO = DecimalField(max_digits=14, decimal_places=2)
CERO = Value(Decimal("0"), output_field=DINERO)


def _suma_por_paciente(qs, expresion, campo_paciente):
    return Coalesce(
        Subquery(
            qs.filter(**{campo_paciente: OuterRef("pk")})
            .order_by()
            .values(campo_paciente)
            .annotate(s=Sum(expresion, output_field=DINERO))
            .values("s")[:1],
            output_field=DINERO,
        ),
        CERO,
    )


def anotar_saldo(pacientes):
    from apps.caja.models import Pago
    from apps.clinica.models import EstadoItem, ItemPlan

    total_item = ExpressionWrapper(Greatest(
        ExpressionWrapper(F("precio_unitario") * F("cantidad") - F("descuento"), output_field=DINERO),
        CERO,
    ) + F("monto_materiales"), output_field=DINERO)
    realizado = _suma_por_paciente(
        ItemPlan.objects.vigentes().filter(estado=EstadoItem.REALIZADO), total_item, "plan__paciente"
    )
    pagado = _suma_por_paciente(Pago.objects.vigentes(), F("monto"), "paciente")
    return pacientes.annotate(total_realizado_db=realizado, total_pagado_db=pagado).annotate(
        saldo_db=ExpressionWrapper(F("total_realizado_db") - F("total_pagado_db"), output_field=DINERO)
    )


_VARIANTES = {
    "a": "aáàäâ", "e": "eéèëê", "i": "iíìïî", "o": "oóòöô", "u": "uúùüû", "n": "nñ", "c": "cç",
}


def _patron_sin_acentos(palabra):
    """'gomez' -> 'g[oóòöô]m[eéèëê]z': encuentra «Gómez» escribiendo sin tilde, y al revés."""
    from unicodedata import normalize

    base = normalize("NFD", palabra.lower())
    base = "".join(ch for ch in base if not 0x300 <= ord(ch) <= 0x36F)
    return "".join(f"[{_VARIANTES[ch]}]" if ch in _VARIANTES else re.escape(ch) for ch in base)


def _patron_digitos(digitos):
    """'0414123' -> '0\\D*4\\D*1...': encuentra el número aunque tenga guiones o espacios."""
    return r"\D*".join(digitos)


def buscar(pacientes, texto):
    """Filtra por nombre, apellido, cédula o teléfono.

    Cada palabra debe aparecer en nombres, apellidos, cédula o teléfono. Los
    números se comparan ignorando guiones, puntos y espacios, así «12.345.678»
    encuentra «V-12345678», «gomez» encuentra «Gómez» y «04141234567» encuentra «+58 414-123 4567».
    """
    for palabra in (texto or "").split():
        digitos = re.sub(r"\D", "", palabra)
        sin_acentos = _patron_sin_acentos(palabra)
        condicion = Q(nombres__iregex=sin_acentos) | Q(apellidos__iregex=sin_acentos)
        condicion |= Q(cedula__icontains=palabra) | Q(telefono__icontains=palabra)
        if len(digitos) >= 3:
            patron = _patron_digitos(digitos)
            condicion |= Q(cedula__regex=patron) | Q(telefono__regex=patron)
            # Teléfono guardado con código de país y buscado con el 0 local, o al revés.
            if digitos.startswith("0") and len(digitos) > 4:
                condicion |= Q(telefono__regex=_patron_digitos(digitos[1:]))
        pacientes = pacientes.filter(condicion)
    return pacientes


def prioridad_busqueda(texto):
    """Orden de los resultados del buscador: primero la cédula exacta, luego quien
    tiene la primera palabra al inicio del apellido, luego al inicio del nombre.
    Así «gonzalez» muestra antes a «González Pérez» que a «Blanco González»."""
    from django.db.models import Case, IntegerField, When

    palabras = (texto or "").split()
    if not palabras:
        return Value(0, output_field=IntegerField())
    primera = palabras[0]
    inicio = "^" + _patron_sin_acentos(primera)
    casos = []
    digitos = re.sub(r"\D", "", texto)
    if len(digitos) >= 5:
        casos.append(When(cedula__regex=r"^\D*" + _patron_digitos(digitos) + r"$", then=0))
    casos += [When(apellidos__iregex=inicio, then=1), When(nombres__iregex=inicio, then=2)]
    return Case(*casos, default=3, output_field=IntegerField())
