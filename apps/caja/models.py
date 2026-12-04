from decimal import Decimal

from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
from django.db import models
from django.utils import timezone

from apps.cuentas.mixins import Anulable


class MedioPago(models.TextChoices):
    EFECTIVO = "efectivo", "Efectivo"
    TRANSFERENCIA = "transferencia", "Transferencia"
    PAGO_MOVIL = "pago_movil", "Pago móvil"
    TARJETA = "tarjeta", "Tarjeta"
    ZELLE = "zelle", "Zelle"
    OTRO = "otro", "Otro"


class Pago(Anulable):
    """Pago recibido de un paciente. No se borra: se anula con motivo."""

    paciente = models.ForeignKey("pacientes.Paciente", on_delete=models.PROTECT, related_name="pagos")
    plan = models.ForeignKey(
        "clinica.PlanTratamiento", on_delete=models.PROTECT, related_name="pagos", null=True, blank=True
    )
    cita = models.ForeignKey("agenda.Cita", on_delete=models.PROTECT, related_name="pagos", null=True, blank=True)
    fecha = models.DateTimeField(default=timezone.now)
    monto = models.DecimalField(max_digits=12, decimal_places=2, validators=[MinValueValidator(Decimal("0.01"))])
    medio = models.CharField(max_length=20, choices=MedioPago.choices, default=MedioPago.EFECTIVO)
    referencia = models.CharField(max_length=100, blank=True, help_text="N.º de transferencia, comprobante, etc.")
    notas = models.TextField(blank=True)

    class Meta:
        ordering = ["-fecha"]
        indexes = [models.Index(fields=["fecha"])]

    def __str__(self):
        return f"{self.paciente} · {self.monto} · {self.fecha:%d/%m/%Y}"

    def clean(self):
        if self.plan_id and self.paciente_id and self.plan.paciente_id != self.paciente_id:
            raise ValidationError({"plan": "El plan es de otro paciente."})
