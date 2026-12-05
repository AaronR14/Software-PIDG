"""Reglas que crean o cierran controles solos."""

from django.utils import timezone

from apps.agenda.models import EstadoCita

from .intervalos import sumar
from .models import ABIERTOS, Control, EstadoControl


def _motivo(prestacion, dientes):
    nombre = prestacion.nombre[:1].lower() + prestacion.nombre[1:]
    texto = f"Control de {nombre}"
    if dientes:
        texto += " (" + ", ".join(str(d) for d in sorted(dientes)) + ")"
    return texto[:150]


def controles_por_tratamientos(evolucion, items, usuario):
    """Al realizar tratamientos que piden control (limpieza a los 6 meses…), crea uno por tratamiento.

    El tiempo (días, semanas, meses o años) sale del ítem del plan: se fija al agregarlo, precargado de
    la lista de precios.

    Si varios ítems son del mismo tratamiento (tres resinas) queda un solo control con los dientes.
    Un tratamiento de boca completa (limpieza) reemplaza el control abierto que tuviera el paciente
    para ese mismo tratamiento: ya se hizo, ahora toca el siguiente.
    """
    por_prestacion = {}
    for item in items:
        control = item.control  # lo del ítem (fijado en el plan) o, si no tiene, lo de la lista de precios
        if control:
            grupo = por_prestacion.setdefault((item.prestacion_id, control), (item.prestacion, control, set()))
            grupo[2].update([item.diente] if item.diente else [])
    dia = timezone.localtime(evolucion.fecha).date()
    creados = []
    for prestacion, (cantidad, unidad), dientes in por_prestacion.values():
        if not prestacion.por_diente:
            for viejo in Control.objects.filter(paciente=evolucion.paciente, prestacion=prestacion,
                                                estado=EstadoControl.PENDIENTE):
                viejo.cerrar(EstadoControl.HECHO, usuario, f"Se hizo en la sesión del {dia:%d/%m/%Y}.")
        creados.append(Control.objects.create(
            paciente=evolucion.paciente, fecha=sumar(dia, cantidad, unidad),
            motivo=_motivo(prestacion, dientes), profesional=evolucion.profesional,
            evolucion=evolucion, prestacion=prestacion, creado_por=usuario,
        ))
    return creados


def cumplidos_en_evolucion(evolucion, controles, usuario):
    """Controles que el odontólogo marcó como hechos en esta sesión."""
    dia = timezone.localtime(evolucion.fecha).date()
    for c in controles:
        if c.abierto:
            c.cerrar(EstadoControl.HECHO, usuario, f"Hecho en la sesión del {dia:%d/%m/%Y}.")


def seguir_cita(cita):
    """Lleva el control al paso de su cita: atendida → hecho; cancelada o no asistió → volver a llamar."""
    for control in Control.objects.filter(cita=cita).exclude(estado=EstadoControl.DESCARTADO):
        if cita.estado == EstadoCita.ATENDIDA and control.estado != EstadoControl.HECHO:
            control.cerrar(EstadoControl.HECHO, None,
                           f"Atendido en la cita del {timezone.localtime(cita.inicio):%d/%m/%Y}.")
        elif cita.estado in (EstadoCita.CANCELADA, EstadoCita.NO_ASISTIO) and control.estado in ABIERTOS:
            if control.estado != EstadoControl.PENDIENTE:
                control.estado = EstadoControl.PENDIENTE
                control.save(update_fields=["estado"])
        elif cita.estado in (EstadoCita.AGENDADA, EstadoCita.CONFIRMADA) and control.estado == EstadoControl.PENDIENTE:
            control.estado = EstadoControl.AGENDADO
            control.save(update_fields=["estado"])
