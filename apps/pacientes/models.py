import uuid
from datetime import date
from pathlib import Path
from decimal import Decimal

from django.db import models
from django.db.models import Sum

from apps.cuentas.mixins import Auditado


class Denticion(models.TextChoices):
    PERMANENTE = "permanente", "Permanente"
    TEMPORAL = "temporal", "Primaria (temporal)"
    MIXTA = "mixta", "Mixta (primaria y permanente)"


# SUPUESTO: rangos de edad habituales. El primer molar permanente sale hacia
# los 6 años y el último diente primario se cambia hacia los 12. Si un
# paciente no encaja (erupción temprana o tardía), el odontólogo fija la
# dentición a mano en el odontograma y eso manda sobre la edad.
EDAD_MIXTA_DESDE = 6
EDAD_PERMANENTE_DESDE = 13


def denticion_por_edad(edad):
    """Dentición esperada para una edad en años, o None si no se conoce la edad."""
    if edad is None:
        return None
    if edad < EDAD_MIXTA_DESDE:
        return Denticion.TEMPORAL
    if edad < EDAD_PERMANENTE_DESDE:
        return Denticion.MIXTA
    return Denticion.PERMANENTE


def ruta_foto(instancia, nombre):
    """Nombre al azar: la foto no se adivina por el número del paciente."""
    return f"pacientes/fotos/{uuid.uuid4().hex}{Path(nombre).suffix.lower()}"


class Paciente(Auditado):
    """Datos del paciente.

    Aquí solo van datos personales y administrativos. Los antecedentes
    médicos, alergias y medicamentos viven en la ficha clínica
    (`clinica.Antecedentes`), que recepción no ve. `CAMPOS_CLINICOS` son los
    pocos campos de este modelo que recepción tampoco debe ver.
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

    # Solo odontólogo
    denticion = models.CharField(
        "dentición", max_length=12, choices=Denticion.choices, blank=True,
        help_text="Vacío: se decide por la edad (primaria hasta 5 años, mixta de 6 a 12, permanente desde 13).",
    )

    foto = models.FileField(
        "foto", upload_to=ruta_foto, blank=True,
        help_text="Opcional. Sale en un círculo en la cabecera del paciente. JPG, PNG o WEBP de hasta 5 MB.",
    )
    notas = models.TextField("notas administrativas", blank=True)
    activo = models.BooleanField(default=True)

    CAMPOS_CLINICOS = ("denticion",)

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
    def iniciales(self):
        """«Rachel Cohen Méndez» -> «RC»: va en el círculo cuando no hay foto."""
        return "".join(t[:1] for t in (self.nombres.split()[:1] + self.apellidos.split()[:1])).upper()

    @property
    def historia(self):
        """Número de historia: el número del paciente con cinco cifras."""
        return f"{self.pk:05d}" if self.pk else ""

    @property
    def edad(self):
        if not self.fecha_nacimiento:
            return None
        hoy = date.today()
        n = self.fecha_nacimiento
        return hoy.year - n.year - ((hoy.month, hoy.day) < (n.month, n.day))

    @property
    def denticion_por_edad(self):
        return denticion_por_edad(self.edad)

    @property
    def denticion_efectiva(self):
        """La fijada a mano; si no, la de su edad; sin fecha de nacimiento, permanente."""
        return self.denticion or self.denticion_por_edad or Denticion.PERMANENTE

    @property
    def denticion_origen(self):
        """"manual", "edad" o "sin_fecha": de dónde sale `denticion_efectiva`."""
        if self.denticion:
            return "manual"
        return "edad" if self.edad is not None else "sin_fecha"

    def get_denticion_efectiva_display(self):
        return Denticion(self.denticion_efectiva).label

    def get_denticion_por_edad_display(self):
        return Denticion(self.denticion_por_edad).label if self.denticion_por_edad else ""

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
