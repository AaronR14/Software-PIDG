from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models

from apps.cuentas.mixins import Auditado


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

    class Meta:
        ordering = ["inicio"]
        indexes = [models.Index(fields=["inicio"])]

    def __str__(self):
        return f"{self.paciente} · {self.inicio:%d/%m/%Y %H:%M}"

    def clean(self):
        if self.inicio and self.fin and self.fin <= self.inicio:
            raise ValidationError({"fin": "La cita debe terminar después de empezar."})
        if self.plan_id and self.paciente_id and self.plan.paciente_id != self.paciente_id:
            raise ValidationError({"plan": "El plan es de otro paciente."})
