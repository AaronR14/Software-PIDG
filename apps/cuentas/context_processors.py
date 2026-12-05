import hashlib

from django.conf import settings
from django.contrib.staticfiles import finders


def _version_estilos():
    """Huella de app.css y los scripts: cambia con cada versión, así el navegador (o la app
    instalada) no usa una copia vieja."""
    huella = hashlib.md5(usedforsecurity=False)
    for nombre in ("css/app.css", "js/sin-rueda.js", "js/filas-enlace.js", "js/fechas.js"):
        ruta = finders.find(nombre)
        if ruta:
            with open(ruta, "rb") as f:
                huella.update(f.read())
    return huella.hexdigest()[:10]


_VERSION_ESTILOS = _version_estilos()


def consultorio(request):
    return {
        "CONSULTORIO_NOMBRE": settings.CONSULTORIO_NOMBRE,
        "CONSULTORIO_MONEDA": settings.CONSULTORIO_MONEDA,
        "VERSION_ESTILOS": _VERSION_ESTILOS,
    }


# Pestañas fijas bajo el saludo (uso diario) y opciones de menor uso de la barra superior.
# La primera ruta que coincide decide cuál se marca; el resto se compara por namespace.
_ZONA_POR_RUTA = {
    "inicio": "semana",
    "agenda:dia": "hoy",
    "agenda:google": "google",
    "agenda:correo": "correo",
    "clinica:prestaciones": "precios",
    "clinica:prestaciones_precios": "precios",
    "clinica:prestacion_nueva": "precios",
    "clinica:prestacion_editar": "precios",
    "caja:liquidacion": "liquidacion",
    "caja:porcentajes": "liquidacion",
    "respaldo": "respaldo",
}
_ZONA_POR_APP = {"agenda": "semana", "pacientes": "pacientes", "clinica": "pacientes", "caja": "caja"}


def zona_actual(request):
    """Indica qué pestaña u opción del menú corresponde a la página abierta."""
    match = getattr(request, "resolver_match", None)
    if match is None:
        return {}
    zona = _ZONA_POR_RUTA.get(match.view_name) or _ZONA_POR_APP.get(match.namespace, "")
    return {"zona": zona}
