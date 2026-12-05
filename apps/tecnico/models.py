"""Órdenes de trabajo para el técnico dental (coronas, prótesis, placas…).

Funcionan como un récipe: se crean desde la ficha del paciente (o desde un
tratamiento del plan), se imprimen en PDF para que viajen con el trabajo y
listo. No se editan: si tienen un error se anulan con motivo y se hace otra.

El pago al técnico dental no pasa por el consultorio: lo arregla el paciente
aparte, por eso la orden no lleva costo ni entra en caja ni en la liquidación.
"""

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone

from apps.clinica import fdi
from apps.cuentas.mixins import Anulable, Auditado


class Tecnico(Auditado):
    """Técnico dental con el que trabaja el consultorio. La lista la editan los odontólogos."""

    nombre = models.CharField(max_length=120, unique=True, help_text="Del técnico o de su taller.")
    contacto = models.CharField("persona de contacto", max_length=120, blank=True)
    telefono = models.CharField("teléfono", max_length=40, blank=True)
    correo = models.EmailField(blank=True)
    direccion = models.CharField("dirección", max_length=255, blank=True)
    dias_habituales = models.PositiveSmallIntegerField(
        "días que suele tardar", null=True, blank=True,
        help_text="Para proponer la fecha de entrega al crear una orden.",
    )
    notas = models.TextField(blank=True, help_text="Horario de retiro, dirección de envío, etc.")
    activo = models.BooleanField(default=True, help_text="Desmarca para dejar de ofrecerlo.")

    class Meta:
        verbose_name = "técnico dental"
        verbose_name_plural = "técnicos dentales"
        ordering = ["nombre"]

    def __str__(self):
        return self.nombre


# Lo que acompaña al trabajo (casillas en la orden y en el PDF).
ADJUNTOS = [
    ("impresion", "Impresión"),
    ("modelos", "Modelos de yeso"),
    ("antagonista", "Antagonista"),
    ("mordida", "Registro de mordida"),
    ("escaneo", "Escaneo digital (enviado por correo)"),
    ("fotos", "Fotos"),
    ("provisional", "Provisional"),
    ("trabajo", "Trabajo para ajustar o repetir"),
]

# Trabajos frecuentes que se sugieren al escribir (se puede escribir cualquier otro).
TRABAJOS_FRECUENTES = [
    "Corona de zirconio", "Corona metal-porcelana", "Corona de disilicato de litio (e.max)", "Corona provisional",
    "Incrustación (inlay/onlay)", "Carilla de porcelana", "Perno muñón colado", "Puente fijo",
    "Prótesis parcial removible (esquelética)", "Prótesis parcial acrílica", "Prótesis total",
    "Rebase de prótesis", "Reparación de prótesis", "Placa miorrelajante", "Retenedor", "Guarda oclusal",
    "Férula de blanqueamiento", "Modelos de estudio", "Encerado diagnóstico", "Corona sobre implante",
]
MATERIALES_FRECUENTES = [
    "Zirconio", "Zirconio monolítico", "Disilicato de litio", "Metal-porcelana", "Porcelana", "Resina",
    "Acrílico", "Cromo-cobalto", "Acetato", "PMMA",
]


def normalizar_dientes(texto):
    """'11 21, 22' → '11, 21, 22'. Acepta comas, espacios o guiones; valida que sean dientes FDI."""
    piezas = [p for p in str(texto or "").replace(",", " ").replace(";", " ").replace("-", " ").split() if p]
    salida = []
    for p in piezas:
        if not p.isdigit() or int(p) not in fdi.DIENTES_VALIDOS:
            raise ValidationError(f"«{p}» no es un diente FDI válido (ej.: 11, 26, 36, 55).")
        if int(p) not in salida:
            salida.append(int(p))
    return ", ".join(str(d) for d in salida)


def lista_dientes(texto):
    return [int(p) for p in str(texto or "").replace(",", " ").split() if p.isdigit()]


CAMPOS_ANULACION = {"anulado", "motivo_anulacion", "anulado_por", "anulado_en"}


class OrdenTecnico(Anulable):
    """Orden emitida. Inmutable salvo para anularla, como un récipe."""

    paciente = models.ForeignKey("pacientes.Paciente", on_delete=models.PROTECT, related_name="ordenes_tecnico")
    odontologo = models.ForeignKey(
        settings.AUTH_USER_MODEL, verbose_name="odontólogo", on_delete=models.PROTECT,
        related_name="ordenes_tecnico", help_text="Quien hace el tratamiento y firma la orden.",
    )
    tecnico = models.ForeignKey(Tecnico, verbose_name="técnico dental", on_delete=models.PROTECT, related_name="ordenes")
    item_plan = models.ForeignKey(
        "clinica.ItemPlan", verbose_name="tratamiento del plan", on_delete=models.PROTECT,
        related_name="ordenes_tecnico", null=True, blank=True,
    )
    trabajo = models.CharField(max_length=150, help_text="Ej.: Corona de zirconio.")
    dientes = models.CharField(max_length=120, blank=True, help_text="FDI separados por coma. Vacío = no aplica.")
    material = models.CharField(max_length=100, blank=True)
    color = models.CharField(max_length=40, blank=True, help_text="Ej.: A2 (guía VITA). Puedes anotar cervical/incisal.")
    adjuntos = models.JSONField("se envía", default=list, blank=True)
    instrucciones = models.TextField(blank=True)
    fecha_orden = models.DateField("fecha de la orden", default=timezone.localdate)
    entrega_fecha = models.DateField("devolver el", null=True, blank=True,
                                     help_text="Cuándo debe estar de vuelta en el consultorio.")
    entrega_hora = models.TimeField("a las", null=True, blank=True)

    class Meta:
        verbose_name = "orden al técnico dental"
        verbose_name_plural = "órdenes al técnico dental"
        ordering = ["-fecha_orden", "-id"]

    def __str__(self):
        return f"Orden N.º {self.numero} · {self.trabajo} · {self.paciente}"

    @property
    def numero(self):
        return f"{self.pk:05d}" if self.pk else "—"

    def clean(self):
        try:
            self.dientes = normalizar_dientes(self.dientes)
        except ValidationError as e:
            raise ValidationError({"dientes": e.messages})
        if self.entrega_hora and not self.entrega_fecha:
            raise ValidationError({"entrega_fecha": "Indica la fecha de entrega."})

    def save(self, *args, **kwargs):
        campos = set(kwargs.get("update_fields") or ())
        if self.pk and not (campos and campos <= CAMPOS_ANULACION):
            raise ValidationError("Una orden emitida no se modifica. Si tiene un error, anúlala y haz otra.")
        super().save(*args, **kwargs)

    @property
    def lista_dientes(self):
        return lista_dientes(self.dientes)

    @property
    def nombres_adjuntos(self):
        nombres = dict(ADJUNTOS)
        return [nombres.get(a, a) for a in self.adjuntos or []]
