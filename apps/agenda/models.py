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


class EstadoGoogle(models.TextChoices):
    PENDIENTE = "", "Sin sincronizar"
    OK = "ok", "En Google Calendar"
    ERROR = "error", "Error al sincronizar"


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

    # Copia en Google Calendar (ver apps/agenda/google_calendar.py). El id del
    # evento lo genera este programa, así reintentar nunca duplica la cita.
    google_evento_id = models.CharField(max_length=64, blank=True, editable=False)
    google_estado = models.CharField(max_length=5, choices=EstadoGoogle.choices, blank=True, editable=False)
    google_error = models.CharField(max_length=300, blank=True, editable=False)
    google_sincronizado_en = models.DateTimeField(null=True, blank=True, editable=False)

    # Correo al paciente con la cita y un .ics (ver apps/agenda/correo.py).
    enviar_correo = models.BooleanField("enviar la cita por correo al paciente", default=False)
    correo_enviado_en = models.DateTimeField(null=True, blank=True, editable=False)
    correo_error = models.CharField(max_length=300, blank=True, editable=False)
    # Versión del .ics: el calendario del paciente reemplaza la cita por la de mayor número.
    correo_secuencia = models.PositiveIntegerField(default=0, editable=False)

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
