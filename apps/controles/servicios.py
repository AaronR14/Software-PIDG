"""Reglas que crean o cierran controles solos."""

from django.utils import timezone

from apps.agenda.models import EstadoCita

from .models import ABIERTOS, Control, EstadoControl, sumar_meses


def _motivo(prestacion, dientes):
    nombre = prestacion.nombre[:1].lower() + prestacion.nombre[1:]
    texto = f"Control de {nombre}"
    if dientes:
        texto += " (" + ", ".join(str(d) for d in sorted(dientes)) + ")"
    return texto[:150]


def controles_por_tratamientos(evolucion, items, usuario):
    """Al realizar tratamientos que piden control (limpieza a los 6 meses…), crea uno por tratamiento.

    Si varios ítems son del mismo tratamiento (tres resinas) queda un solo control con los dientes.
    Un tratamiento de boca completa (limpieza) reemplaza el control abierto que tuviera el paciente
    para ese mismo tratamiento: ya se hizo, ahora toca el siguiente.
    """
    por_prestacion = {}
    for item in items:
        p = item.prestacion
        if p.control_meses:
            por_prestacion.setdefault(p.pk, (p, set()))[1].update([item.diente] if item.diente else [])
    dia = timezone.localtime(evolucion.fecha).date()
    creados = []
    for prestacion, dientes in por_prestacion.values():
        if not prestacion.por_diente:
            for viejo in Control.objects.filter(paciente=evolucion.paciente, prestacion=prestacion,
                                                estado=EstadoControl.PENDIENTE):
                viejo.cerrar(EstadoControl.HECHO, usuario, f"Se hizo en la sesión del {dia:%d/%m/%Y}.")
        creados.append(Control.objects.create(
            paciente=evolucion.paciente, fecha=sumar_meses(dia, prestacion.control_meses),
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
