"""Piezas comunes a los modelos: auditoría y anulación en lugar de borrado."""

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone


class Auditado(models.Model):
    """Guarda quién creó el registro y cuándo."""

    creado_en = models.DateTimeField("creado el", default=timezone.now, editable=False)
    creado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name="creado por",
        on_delete=models.PROTECT,
        related_name="+",
        null=True,
        blank=True,
        editable=False,
    )

    class Meta:
        abstract = True


class AnulableQuerySet(models.QuerySet):
    def vigentes(self):
        return self.filter(anulado=False)

    def anulados(self):
        return self.filter(anulado=True)

    def delete(self):
        raise ValidationError("Estos registros no se borran: se anulan con motivo.")


class Anulable(Auditado):
    """Registro clínico o de caja que nunca se borra.

    Para corregir un error se anula con motivo, usuario y fecha, y se crea
    un registro nuevo. Así la historia queda íntegra ante cualquier reclamo.
    """

    anulado = models.BooleanField(default=False, editable=False)
    motivo_anulacion = models.TextField("motivo de anulación", blank=True, editable=False)
    anulado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name="anulado por",
        on_delete=models.PROTECT,
        related_name="+",
        null=True,
        blank=True,
        editable=False,
    )
    anulado_en = models.DateTimeField("anulado el", null=True, blank=True, editable=False)

    objects = AnulableQuerySet.as_manager()

    class Meta:
        abstract = True

    def anular(self, usuario, motivo):
        if self.anulado:
            raise ValidationError("El registro ya está anulado.")
        motivo = (motivo or "").strip()
        if not motivo:
            raise ValidationError("Indica el motivo de la anulación.")
        self.anulado = True
        self.motivo_anulacion = motivo
        self.anulado_por = usuario
        self.anulado_en = timezone.now()
        self.save(update_fields=["anulado", "motivo_anulacion", "anulado_por", "anulado_en"])

    def delete(self, *args, **kwargs):
        raise ValidationError("Este registro no se borra: se anula con motivo.")
