from datetime import date
from decimal import Decimal

from django.db import models
from django.db.models import Sum

from apps.cuentas.mixins import Auditado


class Denticion(models.TextChoices):
    PERMANENTE = "permanente", "Permanente"
    TEMPORAL = "temporal", "Temporal"
    MIXTA = "mixta", "Mixta"


class Paciente(Auditado):
    """Datos del paciente.

    Los campos de antecedentes médicos son solo para el odontólogo: los
    formularios y vistas de recepción no deben mostrarlos (ver
    `CAMPOS_CLINICOS`).
    """

    nombres = models.CharField(max_length=100)
    apellidos = models.CharField(max_length=100)
    cedula = models.CharField("cédula", max_length=20, unique=True, null=True, blank=True)
    fecha_nacimiento = models.DateField("fecha de nacimiento", null=True, blank=True)
    sexo = models.CharField(
        max_length=1, choices=[("F", "Femenino"), ("M", "Masculino"), ("O", "Otro")], blank=True
    )
    telefono = models.CharField("teléfono", max_length=30, blank=True, help_text="Con código de país, para WhatsApp.")
    email = models.EmailField(blank=True)
    direccion = models.CharField("dirección", max_length=255, blank=True)
    contacto_emergencia = models.CharField("contacto de emergencia", max_length=150, blank=True)

    # Antecedentes (solo odontólogo)
    antecedentes_medicos = models.TextField("antecedentes médicos", blank=True)
    alergias = models.TextField(blank=True)
    medicamentos = models.TextField("medicamentos actuales", blank=True)
    denticion = models.CharField(
        "dentición", max_length=12, choices=Denticion.choices, blank=True,
        help_text="Vacío: se decide por edad (mixta en menores de 13).",
    )

    notas = models.TextField("notas administrativas", blank=True)
    activo = models.BooleanField(default=True)

    CAMPOS_CLINICOS = ("antecedentes_medicos", "alergias", "medicamentos", "denticion")

    class Meta:
        ordering = ["apellidos", "nombres"]
        indexes = [
            models.Index(fields=["apellidos", "nombres"]),
            models.Index(fields=["telefono"]),
        ]

    def __str__(self):
        return f"{self.apellidos}, {self.nombres}"

    @property
    def nombre_completo(self):
        return f"{self.nombres} {self.apellidos}"

    @property
    def edad(self):
        if not self.fecha_nacimiento:
            return None
        hoy = date.today()
        n = self.fecha_nacimiento
        return hoy.year - n.year - ((hoy.month, hoy.day) < (n.month, n.day))

    @property
    def denticion_efectiva(self):
        if self.denticion:
            return self.denticion
        if self.edad is not None and self.edad < 13:
            return Denticion.MIXTA
        return Denticion.PERMANENTE

    def total_realizado(self):
        """Valor de los ítems de tratamiento ya realizados (lo que se debe)."""
        from apps.clinica.models import EstadoItem, ItemPlan

        total = Decimal("0")
        for item in ItemPlan.objects.vigentes().filter(
            plan__paciente=self, estado=EstadoItem.REALIZADO
        ):
            total += item.total
        return total

    def total_pagado(self):
        from apps.caja.models import Pago

        r = Pago.objects.vigentes().filter(paciente=self).aggregate(s=Sum("monto"))
        return r["s"] or Decimal("0")

    def saldo(self):
        """Positivo: el paciente debe. Negativo: tiene saldo a favor."""
        return self.total_realizado() - self.total_pagado()
