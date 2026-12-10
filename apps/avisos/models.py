"""Avisos automáticos con reglas fijas (sin IA y sin costo).

- Recordatorio de cita por correo al paciente el día antes.
- Lista de controles de hoy por correo al consultorio cada mañana.

La configuración la cambia el administrador en el menú Correo.
"""

from django.core.validators import MaxValueValidator
from django.db import models


class ConfigAvisos(models.Model):
    """Una sola fila (pk=1). Se crea sola la primera vez que se pide."""

    recordar_citas = models.BooleanField(
        "recordar la cita por correo al paciente el día antes", default=True,
        help_text="Solo a las citas con la casilla «Enviar la cita por correo al paciente» y si el paciente tiene correo.",
    )
    correo_controles = models.CharField(
        "enviar cada mañana la lista de controles a", max_length=300, blank=True,
        help_text="Uno o varios correos separados por comas. Vacío = no se envía.",
    )
    hora = models.PositiveSmallIntegerField(
        "enviar desde las", default=7, validators=[MaxValueValidator(20)],
        help_text="Hora de la mañana desde la que salen los avisos del día (formato 24 h).",
    )

    class Meta:
        verbose_name = "configuración de avisos"
        verbose_name_plural = "configuración de avisos"

    def __str__(self):
        return "Avisos automáticos"

    @classmethod
    def actual(cls):
        return cls.objects.get_or_create(pk=1)[0]

    @property
    def destinos_controles(self):
        return [d.strip().lower() for d in self.correo_controles.replace(";", ",").split(",") if d.strip()]


class TipoAviso(models.TextChoices):
    CONTROLES = "controles", "Lista de controles del día"


class AvisoDiario(models.Model):
    """Registro de cada aviso diario: impide que salga dos veces el mismo día."""

    tipo = models.CharField(max_length=20, choices=TipoAviso.choices)
    fecha = models.DateField()
    creado_en = models.DateTimeField(auto_now_add=True)
    enviado_en = models.DateTimeField(null=True, blank=True)
    destino = models.CharField(max_length=300, blank=True)
    cantidad = models.PositiveIntegerField(default=0)
    error = models.CharField(max_length=300, blank=True)

    class Meta:
        verbose_name = "aviso diario"
        verbose_name_plural = "avisos diarios"
        ordering = ["-fecha", "tipo"]
        constraints = [models.UniqueConstraint(fields=["tipo", "fecha"], name="un_aviso_por_tipo_y_dia")]

    def __str__(self):
        return f"{self.get_tipo_display()} · {self.fecha:%d/%m/%Y}"
