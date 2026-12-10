from django.utils import timezone

# Pantallas donde aparece el aviso de controles del día (las que se abren al entrar).
ZONAS = {"agenda", "hoy"}
CLAVE = "avisos_controles_oculto"


def aviso_controles(request):
    """Aviso arriba de la agenda para recepción y el administrador: a quién toca llamar hoy."""
    user = getattr(request, "user", None)
    if not user or not user.is_authenticated or not (user.is_superuser or user.es_recepcion):
        return {}
    match = getattr(request, "resolver_match", None)
    if match is None:
        return {}
    from apps.cuentas.context_processors import _ZONA_POR_APP, _ZONA_POR_RUTA

    zona = _ZONA_POR_RUTA.get(match.view_name) or _ZONA_POR_APP.get(match.namespace, "")
    hoy = timezone.localdate()
    if zona not in ZONAS or request.session.get(CLAVE) == hoy.isoformat():
        return {}
    from .servicios import controles_del_dia

    de_hoy, atrasados = controles_del_dia(hoy)
    n_atrasados = atrasados.count()
    if not de_hoy and not n_atrasados:
        return {}
    return {"aviso_controles": {"hoy": len(de_hoy), "atrasados": n_atrasados}}


def citas_sin_recordar(request):
    """Número junto a «Recordar citas» en el menú: citas de mañana que nadie ha recordado."""
    user = getattr(request, "user", None)
    if not user or not user.is_authenticated:
        return {}
    from .servicios import sin_recordar

    return {"citas_sin_recordar": sin_recordar().count()}
