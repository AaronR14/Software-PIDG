"""Récipes (recetas) e indicaciones para el paciente.

Como se usa en Venezuela, cada récipe tiene dos partes: el récipe propiamente
dicho (medicamento, presentación y cantidad, para la farmacia) y las
indicaciones (cómo tomarlo, y los cuidados después del tratamiento, para el
paciente). Un récipe emitido no se edita ni se borra: si tiene un error se
anula con motivo y se hace uno nuevo.
"""

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone

from apps.cuentas.mixins import Anulable, Auditado

CAMPOS_ANULACION = {"anulado", "motivo_anulacion", "anulado_por", "anulado_en"}


class Medicamento(Auditado):
    """Lista de medicamentos frecuentes del consultorio. La editan los odontólogos.

    Al recetar se autocompleta con esta lista (los más usados primero) y se
    precargan la presentación, la cantidad y la posología habituales. Cambiar
    la lista no cambia los récipes ya emitidos: cada uno guarda su copia.
    """

    nombre = models.CharField("medicamento y concentración", max_length=150, unique=True,
                              help_text="Ej.: Amoxicilina 500 mg.")
    presentacion = models.CharField("presentación", max_length=80, blank=True,
                                    help_text="Ej.: cápsulas, tabletas, enjuague bucal 250 ml.")
    cantidad = models.PositiveSmallIntegerField("cantidad habitual", null=True, blank=True)
    indicacion = models.CharField("posología habitual", max_length=250, blank=True,
                                  help_text="Ej.: 1 cápsula cada 8 horas por 7 días.")
    activo = models.BooleanField(default=True, help_text="Desmarca para dejar de sugerirlo.")
    usos = models.PositiveIntegerField(default=0, editable=False)

    class Meta:
        verbose_name = "medicamento"
        verbose_name_plural = "medicamentos"
        ordering = ["nombre"]

    def __str__(self):
        return self.nombre


class PlantillaIndicaciones(Auditado):
    """Indicaciones para después de un tratamiento (extracción, endodoncia…). Editables."""

    nombre = models.CharField("tratamiento", max_length=120, unique=True)
    texto = models.TextField(help_text="Una indicación por línea. Las líneas que empiezan con «-» salen como viñetas.")
    activo = models.BooleanField(default=True, help_text="Desmarca para dejar de ofrecerla.")
    actualizado_en = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "plantilla de indicaciones"
        verbose_name_plural = "plantillas de indicaciones"
        ordering = ["nombre"]

    def __str__(self):
        return self.nombre


class Recipe(Anulable):
    """Récipe emitido a un paciente. Inmutable salvo para anularlo."""

    paciente = models.ForeignKey("pacientes.Paciente", on_delete=models.PROTECT, related_name="recipes")
    profesional = models.ForeignKey(settings.AUTH_USER_MODEL, verbose_name="odontólogo", on_delete=models.PROTECT,
                                    related_name="recipes")
    evolucion = models.ForeignKey("clinica.Evolucion", on_delete=models.PROTECT, null=True, blank=True,
                                  related_name="recipes", help_text="Sesión en la que se indicó, si aplica.")
    fecha = models.DateField(default=timezone.localdate)
    titulo_indicaciones = models.CharField("indicaciones para", max_length=120, blank=True)
    indicaciones = models.TextField("indicaciones generales", blank=True)
    alergias = models.CharField("alergias registradas al emitirlo", max_length=500, blank=True)
    # Copia de los datos del odontólogo el día que se emitió (si luego cambian, el récipe no cambia).
    datos_profesional = models.JSONField(default=dict, blank=True, editable=False)
    firma_profesional = models.BinaryField(null=True, blank=True, editable=False)

    class Meta:
        verbose_name = "récipe"
        verbose_name_plural = "récipes"
        ordering = ["-fecha", "-id"]

    def __str__(self):
        return f"Récipe N.º {self.pk} · {self.paciente} · {self.fecha:%d/%m/%Y}"

    def save(self, *args, **kwargs):
        if self.pk and not (set(kwargs.get("update_fields") or ()) and set(kwargs["update_fields"]) <= CAMPOS_ANULACION):
            raise ValidationError("Un récipe emitido no se modifica. Si tiene un error, anúlalo y haz uno nuevo.")
        if not self.pk and not self.datos_profesional:
            p = self.profesional
            self.datos_profesional = {
                "nombre": p.nombre_profesional, "especialidad": p.especialidad, "cedula": p.cedula_identidad,
                "cov": p.cov, "mpps": p.mpps,
            }
            if p.firma_recipe:
                self.firma_profesional = bytes(p.firma_recipe)
        super().save(*args, **kwargs)

    @property
    def items_ordenados(self):
        return self.items.order_by("orden", "id")

    @property
    def registros_profesionales(self):
        d = self.datos_profesional
        partes = [(f"C.I. {d['cedula']}" if d.get("cedula") else ""), (f"COV {d['cov']}" if d.get("cov") else ""),
                  (f"MPPS {d['mpps']}" if d.get("mpps") else "")]
        return " · ".join(p for p in partes if p)

    def lineas_indicaciones(self):
        """[(es_vineta, texto)] para mostrar las indicaciones en pantalla como en el PDF."""
        salida = []
        for linea in self.indicaciones.splitlines():
            linea = linea.strip()
            if linea:
                vineta = linea[0] in "-•*"
                salida.append((vineta, linea[1:].strip() if vineta else linea))
        return salida

    def resumen(self):
        nombres = [i.medicamento for i in self.items_ordenados]
        if self.titulo_indicaciones:
            nombres.append(f"indicaciones de {self.titulo_indicaciones.lower()}")
        elif self.indicaciones:
            nombres.append("indicaciones")
        return ", ".join(nombres)


class ItemRecipe(models.Model):
    """Un medicamento del récipe, con su indicación (posología)."""

    recipe = models.ForeignKey(Recipe, on_delete=models.PROTECT, related_name="items")
    orden = models.PositiveSmallIntegerField(default=0)
    medicamento = models.CharField("medicamento y concentración", max_length=150)
    presentacion = models.CharField("presentación", max_length=80, blank=True)
    cantidad = models.PositiveSmallIntegerField()
    indicacion = models.CharField("posología", max_length=250)

    class Meta:
        verbose_name = "medicamento del récipe"
        verbose_name_plural = "medicamentos del récipe"
        ordering = ["orden", "id"]

    def __str__(self):
        return self.medicamento

    def save(self, *args, **kwargs):
        if self.pk:
            raise ValidationError("Un récipe emitido no se modifica.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("Un récipe emitido no se modifica.")
