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
        "SOPORTE_TELEFONO": settings.CONSULTORIO_SOPORTE_TELEFONO,
    }


# Opción del menú de la izquierda que se marca según la página abierta.
# La primera ruta que coincide decide cuál se marca; el resto se compara por namespace.
_ZONA_POR_RUTA = {
    "inicio": "agenda",
    "agenda:dia": "hoy",
    "agenda:recordar": "recordar",
    "agenda:correo": "correo",
    "clinica:prestaciones": "precios",
    "clinica:prestaciones_precios": "precios",
    "clinica:prestacion_nueva": "precios",
    "clinica:prestacion_editar": "precios",
    "caja:liquidacion": "liquidacion",
    "caja:porcentajes": "porcentajes",
    "caja:tasa": "tasa",
    "caja:cuenta": "pacientes",  # cuenta y cobro de un paciente: se ven desde su historia
    "caja:cobrar": "pacientes",
    "caja:pago": "pacientes",
    "respaldo": "respaldo",
    "ayuda": "ayuda",
    "firmas:plantillas": "precios",
    "firmas:plantilla_nueva": "precios",
    "firmas:plantilla_editar": "precios",
}
_ZONA_POR_APP = {"agenda": "agenda", "pacientes": "pacientes", "clinica": "pacientes", "caja": "caja", "firmas": "pacientes",
                 "controles": "controles", "tecnico": "pacientes", "recetas": "pacientes",
                 "examenes": "pacientes", "inventario": "inventario", "gastos": "gastos"}


# Opciones de la sección «Administración del consultorio» del menú (solo el administrador la ve).
_ZONAS_ADMIN = {"caja", "tasa", "liquidacion", "porcentajes", "precios", "inventario", "gastos", "correo", "respaldo"}


def zona_actual(request):
    """Indica qué opción del menú corresponde a la página abierta."""
    match = getattr(request, "resolver_match", None)
    if match is None:
        return {}
    zona = _ZONA_POR_RUTA.get(match.view_name) or _ZONA_POR_APP.get(match.namespace, "")
    usuario = getattr(request, "user", None)
    es_admin = bool(usuario and usuario.is_authenticated and usuario.is_superuser)
    seccion = "admin" if es_admin and zona in _ZONAS_ADMIN else ("consultorio" if zona else "")
    return {"zona": zona, "seccion_menu": seccion, "controles_por_llamar": _controles_por_llamar(request),
            "inventario_avisos": _inventario_avisos(request)}


def _controles_por_llamar(request):
    """Número junto a Controles en el menú: pacientes a quienes ya les toca y nadie ha agendado."""
    if not getattr(request, "user", None) or not request.user.is_authenticated:
        return 0
    from apps.controles.models import Control

    return Control.objects.vencidos().count()


def _inventario_avisos(request):
    """Número junto a Inventario en el menú: materiales que llegaron al mínimo o están por vencer."""
    if not getattr(request, "user", None) or not request.user.is_authenticated:
        return 0
    from apps.inventario.models import Material

    return Material.objects.con_aviso().count()
