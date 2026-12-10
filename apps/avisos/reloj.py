"""Reloj de los avisos automáticos: corre dentro del mismo programa, sin cron ni costo extra.

La primera visita al programa (incluida la revisión de salud de Render, que
entra cada pocos segundos) arranca un hilo que cada CADA_CUANTO segundos llama
a `servicios.revisar()`. Cada copia del programa tiene su reloj; los envíos se
apartan en la base de datos, así que nunca salen repetidos.

Se apaga con AVISOS_AUTOMATICOS=0 (y en las pruebas). Para un cron externo:
`python manage.py enviar_avisos`.
"""

import logging
import threading
import time

from django.conf import settings
from django.db import close_old_connections

log = logging.getLogger(__name__)

CADA_CUANTO = 10 * 60  # segundos

_arrancado = False
_candado = threading.Lock()

# Dirección con que se abre el programa, para el enlace del correo de controles.
direccion_programa = ""


def automaticos():
    return getattr(settings, "AVISOS_AUTOMATICOS", True)


def _vuelta():
    from . import servicios

    try:
        servicios.revisar()
    except Exception:  # nunca debe tumbar el programa
        log.exception("Avisos: error inesperado")
    finally:
        close_old_connections()


def _bucle():
    time.sleep(30)  # deja que el programa termine de arrancar
    while True:
        _vuelta()
        time.sleep(CADA_CUANTO)


def arrancar():
    global _arrancado
    if _arrancado or not automaticos():
        return
    with _candado:
        if _arrancado:
            return
        _arrancado = True
    threading.Thread(target=_bucle, name="avisos", daemon=True).start()


class AvisosMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        global direccion_programa
        arrancar()
        user = getattr(request, "user", None)
        if user is not None and user.is_authenticated:
            host = request.get_host().split(":")[0]
            if host not in ("127.0.0.1", "localhost", "testserver"):
                direccion_programa = request.build_absolute_uri("/")
        return self.get_response(request)
