from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models

from apps.cuentas.mixins import Auditado
from apps.cuentas.formato import fecha_hora


class EstadoCita(models.TextChoices):
    AGENDADA = "agendada", "Agendada"
    CONFIRMADA = "confirmada", "Confirmada"
    ATENDIDA = "atendida", "Atendida"
    NO_ASISTIO = "no_asistio", "No asistió"
    CANCELADA = "cancelada", "Cancelada"


class Cita(Auditado):
    """Cita en la agenda. Pertenece a un plan de tratamiento cuando lo hay.

    La primera visita (evaluación) todavía no tiene plan, por eso `plan`
    es opcional. Las citas no se borran: se cancelan.
    """

    paciente = models.ForeignKey("pacientes.Paciente", on_delete=models.PROTECT, related_name="citas")
    plan = models.ForeignKey(
        "clinica.PlanTratamiento", on_delete=models.PROTECT, related_name="citas", null=True, blank=True
    )
    profesional = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="citas_asignadas",
        null=True, blank=True,
    )
    inicio = models.DateTimeField()
    fin = models.DateTimeField()
    motivo = models.CharField(max_length=200, blank=True)
    estado = models.CharField(max_length=12, choices=EstadoCita.choices, default=EstadoCita.AGENDADA)
    recordatorio_enviado_en = models.DateTimeField("recordatorio enviado el", null=True, blank=True)
    notas = models.TextField(blank=True)

    # Correo al paciente con la cita y un .ics (ver apps/agenda/correo.py).
    enviar_correo = models.BooleanField("enviar la cita por correo al paciente", default=False)
    correo_enviado_en = models.DateTimeField(null=True, blank=True, editable=False)
    correo_error = models.CharField(max_length=300, blank=True, editable=False)
    # Versión del .ics: el calendario del paciente reemplaza la cita por la de mayor número.
    correo_secuencia = models.PositiveIntegerField(default=0, editable=False)
    # Recordatorio automático por correo el día antes (ver apps/avisos/servicios.py).
    # Guarda la hora de la cita que se recordó: si la cita se mueve, se recuerda de nuevo.
    recordatorio_correo_para = models.DateTimeField(null=True, blank=True, editable=False)
    recordatorio_correo_error = models.CharField(max_length=300, blank=True, editable=False)

    # Invitación en el calendario del odontólogo (ver apps/agenda/calendario_odontologo.py).
    # `calendario_enviado_a` es el correo que hoy tiene la cita en su calendario ("" si nadie).
    calendario_enviado_a = models.EmailField(blank=True, editable=False)
    calendario_secuencia = models.PositiveIntegerField(default=0, editable=False)
    calendario_error = models.CharField(max_length=300, blank=True, editable=False)

    class Meta:
        ordering = ["inicio"]
        indexes = [models.Index(fields=["inicio"])]

    def __str__(self):
        return f"{self.paciente} · {fecha_hora(self.inicio)}"

    def clean(self):
        if self.inicio and self.fin and self.fin <= self.inicio:
            raise ValidationError({"fin": "La cita debe terminar después de empezar."})
        if self.plan_id and self.paciente_id and self.plan.paciente_id != self.paciente_id:
            raise ValidationError({"plan": "El plan es de otro paciente."})
