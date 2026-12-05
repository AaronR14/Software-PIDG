"""Convierte el dibujo del lienzo (data URL PNG) en una imagen limpia y recortada."""

import base64
import binascii
from io import BytesIO

from django.core.exceptions import ValidationError
from PIL import Image

MAX_BYTES = 1_500_000
PREFIJO = "data:image/png;base64,"


def procesar(data_url):
    """Devuelve los bytes PNG de la firma, recortada al trazo y en tinta oscura sobre transparente."""
    if not data_url or not data_url.startswith(PREFIJO):
        raise ValidationError("Falta la firma.")
    try:
        crudo = base64.b64decode(data_url[len(PREFIJO):], validate=True)
    except (binascii.Error, ValueError):
        raise ValidationError("La firma llegó dañada. Inténtalo de nuevo.")
    if len(crudo) > MAX_BYTES:
        raise ValidationError("La firma es demasiado grande.")
    try:
        img = Image.open(BytesIO(crudo))
        img.load()
    except Exception:
        raise ValidationError("La firma llegó dañada. Inténtalo de nuevo.")
    if img.width > 4000 or img.height > 4000:
        raise ValidationError("La firma es demasiado grande.")
    img = img.convert("RGBA")
    caja = img.getchannel("A").getbbox()
    if not caja:
        raise ValidationError("La firma está en blanco.")
    ancho, alto = caja[2] - caja[0], caja[3] - caja[1]
    if ancho < 20 and alto < 20:
        raise ValidationError("La firma es demasiado pequeña: firma de nuevo, más grande.")
    margen = 8
    caja = (max(caja[0] - margen, 0), max(caja[1] - margen, 0),
            min(caja[2] + margen, img.width), min(caja[3] + margen, img.height))
    img = img.crop(caja)
    salida = BytesIO()
    img.save(salida, format="PNG", optimize=True)
    return salida.getvalue()
