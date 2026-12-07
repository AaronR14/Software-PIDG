from django import template

from apps.cuentas import formato

register = template.Library()

# En pantalla, "p. m." no se corta entre líneas: espacios no separables entre la hora y el sufijo.
_NBSP = "\u00a0"


def _junto(texto):
    return texto.replace(" a. m.", _NBSP + "a." + _NBSP + "m.").replace(" p. m.", _NBSP + "p." + _NBSP + "m.")


@register.filter
def hora(valor):
    """{{ cita.inicio|hora }} → 9:30 a. m."""
    return _junto(formato.hora12(valor))


@register.filter
def fecha_hora(valor, fmt="d/m/Y"):
    """{{ pago.fecha|fecha_hora }} → 04/12/2026 9:30 a. m.; acepta otro formato de fecha."""
    return _junto(formato.fecha_hora(valor, fmt))


@register.filter
def fecha_hora_seg(valor, fmt="d/m/Y"):
    """{{ firma.firmado_en|fecha_hora_seg }} → 04/12/2026 9:30:05 a. m. (constancia de firma)."""
    return _junto(formato.fecha_hora(valor, fmt, segundos=True))


@register.filter
def rango_horas(inicio, fin):
    """{{ c.inicio|rango_horas:c.fin }} → 9:00–9:45 a. m."""
    return _junto(formato.rango_horas(inicio, fin))


@register.filter
def hora_corta(valor):
    """{{ cita.inicio|hora_corta }} → 9:30 (sin a. m./p. m., para espacios muy angostos con la hora al lado)."""
    return formato.hora_sin_sufijo(valor) if valor not in (None, "") else ""


@register.filter
def abs_valor(valor):
    """{{ saldo|abs_valor }} → el monto sin signo (para «A favor 35,00»)."""
    try:
        return abs(valor)
    except TypeError:
        return valor


@register.filter
def saldo_texto(valor, moneda=""):
    """{{ p.saldo_db|saldo_texto:"USD" }} → «Debe 75,00 USD», «A favor 35,00 USD» o «Al día» (sin signos que descifrar)."""
    from django.template.defaultfilters import floatformat

    if not valor:
        return "Al día"
    monto = f"{floatformat(abs(valor), '2g')} {moneda}".strip()
    return f"Debe {monto}" if valor > 0 else f"A favor {monto}"
