"""Tasa oficial EURO del BCV: se descarga sola de bcv.org.ve una vez al día.

Cómo se mantiene al día sin pagar nada extra (ni en Render ni en la PC):

* Cada vez que alguien usa el programa, como mucho una vez cada 30 minutos, se
  revisa en segundo plano si falta la tasa de hoy; si falta, se descarga. Nadie
  espera por eso.
* Al abrir «Cobrar» sin ninguna tasa guardada se intenta en el momento (pocos
  segundos como máximo).
* Opcional: `python manage.py actualizar_tasa` sirve para un cron o para el
  Programador de tareas de Windows.

El BCV publica en la tarde la tasa del día hábil siguiente («fecha valor»). La
tasa que rige hoy es la de fecha valor más reciente que no pase de hoy.

Si la página del BCV no responde o cambia, no pasa nada grave: se sigue usando
la última tasa guardada (se muestra su fecha) y el administrador puede
escribirla a mano en Cobros → Tasa BCV. Una tasa escrita a mano no la pisa la
descarga automática.
"""

import logging
import re
import ssl
import threading
import urllib.error
import urllib.request
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation

from django.conf import settings
from django.core.cache import cache
from django.db import close_old_connections
from django.utils import timezone

from .models import OrigenTasa, TasaCambio

log = logging.getLogger(__name__)

URL = "https://www.bcv.org.ve/"
ESPERA_SEGUNDOS = 8
CADA_CUANTO = 30 * 60  # segundos entre revisiones automáticas
CLAVE_REVISION = "tasa-bcv-revisada"
CLAVE_ULTIMO_ERROR = "tasa-bcv-ultimo-error"
# Un salto mayor que este frente a la última tasa no se guarda solo: lo revisa el administrador.
SALTO_MAXIMO = Decimal("0.25")
# Más días que estos sin tasa nueva (fines de semana y feriados incluidos) se avisa como vieja.
DIAS_PARA_VIEJA = 4


class ErrorTasa(Exception):
    pass


@dataclass
class TasaLeida:
    fecha: date
    euro: Decimal
    dolar: Decimal | None
    certificado_verificado: bool = True


def _numero(texto):
    """«1.013,25437333» → Decimal('1013.25437333')."""
    limpio = texto.strip().replace(".", "").replace(",", ".")
    try:
        valor = Decimal(limpio)
    except InvalidOperation:
        raise ErrorTasa(f"No se entiende el número «{texto.strip()}».")
    if valor <= 0:
        raise ErrorTasa("La tasa leída no es mayor que cero.")
    return valor


def _moneda(html, id_bloque):
    m = re.search(r'id="%s".*?<strong[^>]*>\s*([\d.,]+)\s*</strong>' % id_bloque, html, re.S)
    return _numero(m.group(1)) if m else None


def leer_pagina(html):
    """Saca la fecha valor y las tasas EUR y USD de la página de inicio del BCV."""
    euro = _moneda(html, "euro")
    if euro is None:
        raise ErrorTasa("La página del BCV no trae la tasa del euro donde se esperaba (¿cambió la página?).")
    m = re.search(r'content="(\d{4}-\d{2}-\d{2})T[^"]*"[^>]*class="date-display-single"', html) or \
        re.search(r'class="date-display-single"[^>]*content="(\d{4}-\d{2}-\d{2})', html)
    if not m:
        raise ErrorTasa("La página del BCV no trae la «Fecha Valor».")
    return TasaLeida(fecha=date.fromisoformat(m.group(1)), euro=euro, dolar=_moneda(html, "dolar"))


def _bajar(contexto):
    pedido = urllib.request.Request(URL, headers={"User-Agent": "Mozilla/5.0 (consultorio; tasa del dia)"})
    with urllib.request.urlopen(pedido, timeout=ESPERA_SEGUNDOS, context=contexto) as r:
        return r.read(2_000_000).decode("utf-8", "replace")


def descargar():
    """Descarga y lee la página del BCV. Lanza ErrorTasa si no se puede."""
    verificado = True
    try:
        try:
            html = _bajar(ssl.create_default_context())
        except (ssl.SSLCertVerificationError, urllib.error.URLError) as e:
            if not isinstance(getattr(e, "reason", e), ssl.SSLCertVerificationError):
                raise
            # El certificado del BCV a veces viene incompleto. La tasa es un dato público:
            # se lee igual, se marca como no verificada y no se acepta si salta demasiado.
            contexto = ssl.create_default_context()
            contexto.check_hostname = False
            contexto.verify_mode = ssl.CERT_NONE
            html = _bajar(contexto)
            verificado = False
    except ErrorTasa:
        raise
    except Exception as e:  # red caída, página caída, tiempo agotado…
        raise ErrorTasa(f"No se pudo abrir bcv.org.ve ({e.__class__.__name__}).") from e
    leida = leer_pagina(html)
    leida.certificado_verificado = verificado
    return leida


def guardar(leida):
    """Guarda la tasa descargada. Devuelve la TasaCambio, o lanza ErrorTasa si no se debe guardar sola."""
    actual = TasaCambio.objects.filter(fecha=leida.fecha).first()
    if actual and actual.origen == OrigenTasa.MANUAL:
        return actual  # la escrita a mano manda
    anterior = TasaCambio.objects.filter(fecha__lt=leida.fecha).first()
    if anterior and abs(leida.euro / anterior.euro - 1) > SALTO_MAXIMO:
        raise ErrorTasa(
            f"La tasa leída ({leida.euro:.4f}) cambia más de {SALTO_MAXIMO:.0%} frente a la anterior "
            f"({anterior.euro:.4f}). No se guardó sola: revísala y escríbela a mano si es correcta.")
    nota = "" if leida.certificado_verificado else "Leída sin verificar el certificado de bcv.org.ve."
    tasa, _ = TasaCambio.objects.update_or_create(
        fecha=leida.fecha,
        defaults={"euro": leida.euro, "dolar": leida.dolar, "origen": OrigenTasa.BCV, "nota": nota,
                  "actualizada_por": None},
    )
    return tasa


def actualizar():
    """Descarga y guarda. Devuelve la TasaCambio o lanza ErrorTasa (y deja el error para mostrarlo)."""
    try:
        tasa = guardar(descargar())
    except ErrorTasa as e:
        cache.set(CLAVE_ULTIMO_ERROR, {"cuando": timezone.now(), "texto": str(e)}, 2 * 24 * 3600)
        log.warning("Tasa BCV: %s", e)
        raise
    cache.delete(CLAVE_ULTIMO_ERROR)
    return tasa


def ultimo_error():
    return cache.get(CLAVE_ULTIMO_ERROR)


def falta_la_de_hoy(hoy=None):
    hoy = hoy or timezone.localdate()
    return not TasaCambio.objects.filter(fecha__gte=hoy).exists()


def vigente(hoy=None):
    """La tasa que rige hoy (fecha valor más reciente que no pase de hoy), o None."""
    hoy = hoy or timezone.localdate()
    return TasaCambio.objects.filter(fecha__lte=hoy).first() or TasaCambio.objects.order_by("fecha").first()


def es_vieja(tasa, hoy=None):
    hoy = hoy or timezone.localdate()
    return tasa is None or (hoy - tasa.fecha) > timedelta(days=DIAS_PARA_VIEJA)


def automatica():
    return getattr(settings, "TASA_BCV_AUTOMATICA", True)


def vigente_o_descargar():
    """Para Cobrar: si no hay ninguna tasa guardada, intenta bajarla ya (pocos segundos)."""
    tasa = vigente()
    if tasa is None and automatica() and cache.add(CLAVE_REVISION, 1, CADA_CUANTO):
        try:
            actualizar()
        except ErrorTasa:
            pass
        tasa = vigente()
    return tasa


def _revisar():
    try:
        if falta_la_de_hoy():
            actualizar()
    except ErrorTasa:
        pass
    except Exception:  # nunca debe tumbar el programa
        log.exception("Tasa BCV: error inesperado")
    finally:
        close_old_connections()


def revisar_en_segundo_plano():
    """Como mucho cada 30 minutos: si falta la tasa de hoy, la baja sin hacer esperar a nadie."""
    if not automatica() or not cache.add(CLAVE_REVISION, 1, CADA_CUANTO):
        return
    threading.Thread(target=_revisar, name="tasa-bcv", daemon=True).start()


class TasaDiariaMiddleware:
    """Dispara la revisión de la tasa con el uso normal del programa (sin cron ni costo extra)."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        respuesta = self.get_response(request)
        user = getattr(request, "user", None)
        if user is not None and user.is_authenticated:
            revisar_en_segundo_plano()
        return respuesta
