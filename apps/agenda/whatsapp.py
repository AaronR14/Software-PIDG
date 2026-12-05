"""Recordatorio de cita por WhatsApp con un enlace wa.me prellenado.

El envío es manual: el enlace abre WhatsApp (web o en el teléfono) con el
mensaje ya escrito y la persona solo pulsa Enviar. No usa la API de WhatsApp
Business ni tiene costo.
"""

import re
from urllib.parse import quote

from django.conf import settings
from django.utils import timezone
from django.utils.formats import date_format
from apps.cuentas.formato import hora12


def normalizar_telefono(telefono, codigo_pais=None):
    """Devuelve el número en formato internacional solo con dígitos, o "".

    - «+58 414-123 4567» o «0058…» -> 584141234567
    - «0414-1234567» (formato local) -> 58 + 4141234567
    - «4141234567» (sin 0 ni código) -> 58 + 4141234567
    """
    if not telefono:
        return ""
    codigo_pais = codigo_pais if codigo_pais is not None else settings.CONSULTORIO_CODIGO_PAIS
    texto = telefono.strip()
    digitos = re.sub(r"\D", "", texto)
    if not digitos:
        return ""
    if texto.startswith("+"):
        return digitos
    if digitos.startswith("00"):
        return digitos[2:]
    if digitos.startswith("0"):
        return codigo_pais + digitos[1:]
    if len(digitos) <= 10:
        return codigo_pais + digitos
    return digitos


def mensaje_recordatorio(cita):
    inicio = timezone.localtime(cita.inicio)
    dia = date_format(inicio, r"l j \d\e F")
    hora = hora12(inicio)
    return (
        f"Hola {cita.paciente.nombres}, le recordamos su cita en {settings.CONSULTORIO_NOMBRE} "
        f"el {dia} a las {hora}. Por favor, responda SÍ para confirmar o avísenos si necesita "
        f"cambiarla. ¡Gracias!"
    )


def enlace_recordatorio(cita):
    """Enlace wa.me con el mensaje, o "" si el paciente no tiene teléfono."""
    numero = normalizar_telefono(cita.paciente.telefono)
    if not numero:
        return ""
    return f"https://wa.me/{numero}?text={quote(mensaje_recordatorio(cita))}"
