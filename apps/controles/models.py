"""Controles (recall): pacientes a quienes toca llamar para un control o una limpieza.

Un control nace de tres formas: solo, al realizar un tratamiento que lo pide
(p. ej. limpieza a los 6 meses, ver `Prestacion.control_meses`); en la
evolución, cuando el odontólogo fija la fecha; o a mano desde la lista o la
ficha del paciente. Recepción llama al paciente (siempre una persona, nada
automático), anota cada intento y agenda la cita desde la misma lista.
"""

import calendar
from datetime import date

from django.conf import settings
from django.db import models
from django.db.models import Q
from django.db.models.functions import Coalesce
from django.utils import timezone

from apps.cuentas.mixins import Auditado


def sumar_meses(dia, meses):
    """Misma fecha `meses` después; si el día no existe (31 → 30/28), el último del mes."""
    total = dia.month - 1 + meses
    anio, mes = dia.year + total // 12, total % 12 + 1
    return date(anio, mes, min(dia.day, calendar.monthrange(anio, mes)[1]))


class EstadoControl(models.TextChoices):
    PENDIENTE = "pendiente", "Por contactar"
    AGENDADO = "agendado", "Agendado"
    HECHO = "hecho", "Hecho"
    DESCARTADO = "descartado", "Descartado"


ABIERTOS = (EstadoControl.PENDIENTE, EstadoControl.AGENDADO)


class ControlQuerySet(models.QuerySet):
    def con_fecha_efectiva(self):
        """`fecha_efectiva`: cuándo toca llamar (la fecha de «volver a llamar» si se pospuso)."""
        return self.annotate(fecha_efectiva=Coalesce("proximo_contacto", "fecha"))

    def por_contactar(self):
        return self.filter(estado=EstadoControl.PENDIENTE, paciente__activo=True)

    def vencidos(self, hoy=None):
        hoy = hoy or timezone.localdate()
        return self.por_contactar().filter(
            Q(proximo_contacto__lte=hoy) | Q(proximo_contacto__isnull=True, fecha__lte=hoy)
        )


class Control(Auditado):
    paciente = models.ForeignKey("pacientes.Paciente", on_delete=models.PROTECT, related_name="controles")
    fecha = models.DateField("le toca el")
    motivo = models.CharField(max_length=150, help_text="Qué se hará: limpieza, control de la endodoncia del 36…")
    profesional = models.ForeignKey(
        settings.AUTH_USER_MODEL, verbose_name="odontólogo", on_delete=models.PROTECT,
        related_name="controles", null=True, blank=True,
    )
    estado = models.CharField(max_length=10, choices=EstadoControl.choices, default=EstadoControl.PENDIENTE)
    proximo_contacto = models.DateField("volver a llamar el", null=True, blank=True)
    notas = models.CharField(max_length=300, blank=True)

    # De dónde salió (opcional).
    evolucion = models.ForeignKey("clinica.Evolucion", on_delete=models.PROTECT, related_name="controles",
                                  null=True, blank=True)
    prestacion = models.ForeignKey("clinica.Prestacion", verbose_name="tratamiento", on_delete=models.PROTECT,
                                   related_name="controles", null=True, blank=True)

    cita = models.ForeignKey("agenda.Cita", on_delete=models.PROTECT, related_name="controles", null=True, blank=True)
    cerrado_en = models.DateTimeField(null=True, blank=True, editable=False)
    cerrado_por = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+",
                                    null=True, blank=True, editable=False)
    motivo_cierre = models.CharField(max_length=300, blank=True, editable=False)

    objects = ControlQuerySet.as_manager()

    class Meta:
        verbose_name = "control"
        verbose_name_plural = "controles"
        ordering = ["fecha", "id"]
        indexes = [models.Index(fields=["estado", "fecha"])]

    def __str__(self):
        return f"{self.paciente} · {self.motivo} · {self.fecha:%d/%m/%Y}"

    @property
    def abierto(self):
        return self.estado in ABIERTOS

    @property
    def cuando_llamar(self):
        return self.proximo_contacto or self.fecha

    @property
    def dias_vencido(self):
        return (timezone.localdate() - self.cuando_llamar).days

    @property
    def dias_faltan(self):
        return -self.dias_vencido

    @property
    def cita_caida(self):
        """La cita que se le había dado se canceló o no asistió: hay que volver a llamar."""
        from apps.agenda.models import EstadoCita

        return (self.estado == EstadoControl.PENDIENTE and self.cita_id
                and self.cita.estado in (EstadoCita.CANCELADA, EstadoCita.NO_ASISTIO))

    def cerrar(self, estado, usuario=None, motivo=""):
        self.estado = estado
        self.cerrado_en = timezone.now()
        self.cerrado_por = usuario
        self.motivo_cierre = motivo[:300]
        self.save(update_fields=["estado", "cerrado_en", "cerrado_por", "motivo_cierre"])

    def vincular_cita(self, cita):
        self.cita = cita
        self.estado = EstadoControl.AGENDADO
        self.proximo_contacto = None
        self.save(update_fields=["cita", "estado", "proximo_contacto"])


class MedioContacto(models.TextChoices):
    LLAMADA = "llamada", "Llamada"
    WHATSAPP = "whatsapp", "Mensaje (WhatsApp/SMS)"
    CORREO = "correo", "Correo"
    PERSONA = "persona", "En persona"


class ResultadoContacto(models.TextChoices):
    NO_CONTESTA = "no_contesta", "No contestó"
    MENSAJE = "mensaje", "Le dejé mensaje"
    LLAMARA = "llamara", "Va a llamar para agendar"
    MAS_ADELANTE = "mas_adelante", "Pidió que lo llamen más adelante"
    NO_DESEA = "no_desea", "No desea el control (cerrar)"


class ContactoControl(Auditado):
    """Cada intento de contacto: quién llamó, cuándo y qué respondió el paciente."""

    control = models.ForeignKey(Control, on_delete=models.PROTECT, related_name="contactos")
    medio = models.CharField(max_length=10, choices=MedioContacto.choices, default=MedioContacto.LLAMADA)
    resultado = models.CharField(max_length=14, choices=ResultadoContacto.choices)
    nota = models.CharField(max_length=300, blank=True)

    class Meta:
        verbose_name = "contacto"
        ordering = ["-creado_en"]

    def __str__(self):
        return f"{self.get_medio_display()} · {self.get_resultado_display()}"
