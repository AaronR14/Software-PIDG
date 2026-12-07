"""Agenda semanal en cuadrícula por horas: posición, alto y carril de cada cita."""

from datetime import time

from django.utils import timezone

from .models import EstadoCita

PASO = 30  # minutos por fila de la cuadrícula
HORA_DESDE = 8 * 60  # la cuadrícula muestra al menos de 8:00 a. m.…
HORA_HASTA = 18 * 60  # …a 6:00 p. m., y se estira si hay citas fuera
COLORES = 6  # colores de odontólogo en app.css (.color-0 … .color-5)


def _minutos(dt):
    local = timezone.localtime(dt)
    return local.hour * 60 + local.minute


def color_de(profesional_id, orden):
    """Clase de color fija para cada odontólogo, según su lugar en la lista."""
    if profesional_id is None or profesional_id not in orden:
        return "color-sin"
    return f"color-{orden[profesional_id] % COLORES}"


def _carriles(citas):
    """Reparte las citas que se cruzan en carriles lado a lado (como Dentalink o Google Calendar)."""
    grupo, fines, fin_grupo = [], [], -1
    for c in sorted(citas, key=lambda c: (c.g_ini, -c.g_fin)):
        if grupo and c.g_ini >= fin_grupo:
            _cerrar(grupo)
            grupo, fines = [], []
        libre = next((i for i, f in enumerate(fines) if f <= c.g_ini), None)
        if libre is None:
            fines.append(c.g_fin)
            c.carril = len(fines) - 1
        else:
            fines[libre] = c.g_fin
            c.carril = libre
        grupo.append(c)
        fin_grupo = max(fin_grupo, c.g_fin)
    if grupo:
        _cerrar(grupo)


def _cerrar(grupo):
    n = max(c.carril for c in grupo) + 1
    for c in grupo:
        c.carriles = n


def armar(dias, orden_profesionales, ahora):
    """Agrega a cada día y cita lo que la cuadrícula necesita y devuelve las filas de horas.

    Las citas canceladas no ocupan lugar en la cuadrícula: se cuentan aparte en el día.
    """
    desde, hasta = HORA_DESDE, HORA_HASTA
    for d in dias:
        d["en_grilla"] = [c for c in d["citas"] if c.estado != EstadoCita.CANCELADA]
        d["canceladas"] = len(d["citas"]) - len(d["en_grilla"])
        for c in d["en_grilla"]:
            c.g_ini = _minutos(c.inicio)
            c.g_fin = max(_minutos(c.fin), c.g_ini + 15) if timezone.localtime(c.fin).date() == timezone.localtime(
                c.inicio).date() else 24 * 60
            desde = min(desde, c.g_ini // PASO * PASO)
            hasta = max(hasta, -(-c.g_fin // PASO) * PASO)
    for d in dias:
        _carriles(d["en_grilla"])
        for c in d["en_grilla"]:
            c.g_top = c.g_ini - desde
            c.g_alto = c.g_fin - c.g_ini
            c.color = color_de(c.profesional_id, orden_profesionales)
        if d["es_hoy"]:
            m = _minutos(ahora)
            d["ahora"] = m - desde if desde <= m <= hasta else None
    filas = []
    for m in range(desde, hasta, PASO):
        filas.append({"minuto": m - desde, "hora": time(m // 60, m % 60), "entera": m % 60 == 0})
    return {"filas": filas, "alto": hasta - desde}
