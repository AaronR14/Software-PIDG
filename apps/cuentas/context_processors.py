import hashlib
from pathlib import Path

from django.conf import settings
from django.contrib.staticfiles import finders


def _version_estilos():
    """Huella de app.css y los scripts: cambia con cada versión, así el navegador (o la app
    instalada) no usa una copia vieja."""
    huella = hashlib.md5(usedforsecurity=False)
    rutas = [finders.find("css/app.css")]
    for carpeta in settings.STATICFILES_DIRS:
        rutas += sorted(Path(carpeta).glob("js/*.js"))
    for ruta in rutas:
        if ruta:
            huella.update(Path(ruta).read_bytes())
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
    "firmas:plantillas": "precios",
    "firmas:plantilla_nueva": "precios",
    "firmas:plantilla_editar": "precios",
    "laboratorio:ordenes_paciente": "pacientes",
    "laboratorio:orden_nueva": "pacientes",
    "laboratorio:orden_editar": "pacientes",
}
_ZONA_POR_APP = {"agenda": "semana", "pacientes": "pacientes", "clinica": "pacientes", "caja": "caja", "firmas": "pacientes",
                 "controles": "controles", "laboratorio": "laboratorio"}


def zona_actual(request):
    """Indica qué pestaña u opción del menú corresponde a la página abierta."""
    match = getattr(request, "resolver_match", None)
    if match is None:
        return {}
    zona = _ZONA_POR_RUTA.get(match.view_name) or _ZONA_POR_APP.get(match.namespace, "")
    return {"zona": zona, "controles_por_llamar": _controles_por_llamar(request)}


def _controles_por_llamar(request):
    """Número en la pestaña Controles: pacientes a quienes ya les toca y nadie ha agendado."""
    if not getattr(request, "user", None) or not request.user.is_authenticated:
        return 0
    from apps.controles.models import Control

    return Control.objects.vencidos().count()
