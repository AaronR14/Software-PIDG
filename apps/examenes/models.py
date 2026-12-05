"""Órdenes de exámenes de laboratorio clínico (sangre, orina…).

Funcionan como un récipe: el odontólogo marca los exámenes de una lista
editable, se imprime el PDF con sus datos y su firma, el paciente lo lleva al
laboratorio y la orden queda en la ficha. Una orden emitida no se edita: si
tiene un error se anula con motivo y se hace otra.
"""

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone

from apps.cuentas.mixins import Anulable, Auditado

CAMPOS_ANULACION = {"anulado", "motivo_anulacion", "anulado_por", "anulado_en"}


class Categoria(models.TextChoices):
    HEMATOLOGIA = "hematologia", "Hematología"
    COAGULACION = "coagulacion", "Coagulación"
    QUIMICA = "quimica", "Química sanguínea"
    SEROLOGIA = "serologia", "Serología e infecciosas"
    HORMONAS = "hormonas", "Hormonas"
    ORINA = "orina", "Orina"
    OTROS = "otros", "Otros"


class Examen(Auditado):
    """Lista de exámenes que se pueden pedir. La editan los odontólogos."""

    nombre = models.CharField(max_length=120, unique=True)
    categoria = models.CharField("categoría", max_length=12, choices=Categoria.choices, default=Categoria.OTROS)
    preoperatorio = models.BooleanField(
        "parte del preoperatorio", default=False,
        help_text="Se marca solo con el botón «Preoperatorio» al hacer la orden.",
    )
    activo = models.BooleanField(default=True, help_text="Desmarca para dejar de ofrecerlo.")
    orden = models.PositiveSmallIntegerField(default=0, help_text="Para ordenar dentro de su categoría.")
    usos = models.PositiveIntegerField(default=0, editable=False)

    class Meta:
        verbose_name = "examen"
        verbose_name_plural = "exámenes"
        ordering = ["categoria", "orden", "nombre"]

    def __str__(self):
        return self.nombre


class OrdenExamenes(Anulable):
    """Orden emitida. Guarda la copia de los exámenes pedidos y de los datos y la firma del odontólogo."""

    paciente = models.ForeignKey("pacientes.Paciente", on_delete=models.PROTECT, related_name="ordenes_examenes")
    profesional = models.ForeignKey(settings.AUTH_USER_MODEL, verbose_name="odontólogo", on_delete=models.PROTECT,
                                    related_name="ordenes_examenes")
    fecha = models.DateField(default=timezone.localdate)
    examenes = models.JSONField(default=list, help_text="[[categoría, nombre], …] tal como se pidieron.")
    motivo = models.CharField("motivo o diagnóstico", max_length=250, blank=True,
                              help_text="Ej.: evaluación preoperatoria para exodoncia de cordales.")
    indicaciones = models.TextField("indicaciones para el paciente", blank=True,
                                    help_text="Ej.: ayuno de 8 horas.")
    datos_profesional = models.JSONField(default=dict, blank=True, editable=False)
    firma_profesional = models.BinaryField(null=True, blank=True, editable=False)

    class Meta:
        verbose_name = "orden de exámenes"
        verbose_name_plural = "órdenes de exámenes"
        ordering = ["-fecha", "-id"]

    def __str__(self):
        return f"Exámenes N.º {self.pk} · {self.paciente} · {self.fecha:%d/%m/%Y}"

    def save(self, *args, **kwargs):
        campos = set(kwargs.get("update_fields") or ())
        if self.pk and not (campos and campos <= CAMPOS_ANULACION):
            raise ValidationError("Una orden emitida no se modifica. Si tiene un error, anúlala y haz otra.")
        if not self.pk and not self.datos_profesional:
            p = self.profesional
            self.datos_profesional = {"nombre": p.nombre_profesional, "especialidad": p.especialidad,
                                      "cedula": p.cedula_identidad, "cov": p.cov, "mpps": p.mpps}
            if p.firma_recipe:
                self.firma_profesional = bytes(p.firma_recipe)
        super().save(*args, **kwargs)

    def por_categoria(self):
        """[(nombre de la categoría, [exámenes])] en el orden de las categorías."""
        nombres = dict(Categoria.choices)
        grupos = {}
        for cat, nombre in self.examenes:
            grupos.setdefault(cat, []).append(nombre)
        orden = [c for c, _ in Categoria.choices]
        return [(nombres.get(c, "Otros"), grupos[c]) for c in sorted(grupos, key=lambda c: orden.index(c)
                                                                     if c in orden else 99)]

    def resumen(self):
        nombres = [n for _, n in self.examenes]
        return ", ".join(nombres[:4]) + (f" y {len(nombres) - 4} más" if len(nombres) > 4 else "")
