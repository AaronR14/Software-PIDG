"""Inventario de materiales del consultorio: existencias, entradas, salidas y mínimo.

No confundir con los «materiales de casa dental» (clinica.MaterialCasaDental):
esos se compran para el tratamiento de un paciente, se le cobran y se restan en
la liquidación. Aquí están los insumos de uso diario que el consultorio tiene
en el depósito (guantes, anestesia, resinas, gasas...).

La existencia de cada material es la suma de sus movimientos vigentes; se guarda
en el material para listar rápido y se recalcula con cada movimiento o anulación.
"""

from datetime import timedelta
from decimal import Decimal

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
from django.db import models, transaction
from django.db.models import F, Q, Sum
from django.utils import timezone

from apps.cuentas.mixins import Anulable, Auditado

CERO = Decimal("0")
DIAS_AVISO_VENCE = 30


class MaterialQuerySet(models.QuerySet):
    def activos(self):
        return self.filter(activo=True)

    def bajo_minimo(self):
        """Activos con mínimo definido cuya existencia llegó al mínimo o menos."""
        return self.activos().filter(minimo__gt=0, existencia__lte=F("minimo"))

    def por_vencer(self, hoy=None):
        hoy = hoy or timezone.localdate()
        return self.activos().filter(existencia__gt=0, vence__isnull=False,
                                     vence__lte=hoy + timedelta(days=DIAS_AVISO_VENCE))

    def con_aviso(self, hoy=None):
        hoy = hoy or timezone.localdate()
        return self.activos().filter(
            Q(minimo__gt=0, existencia__lte=F("minimo"))
            | Q(existencia__gt=0, vence__isnull=False, vence__lte=hoy + timedelta(days=DIAS_AVISO_VENCE))
        )


class Material(Auditado):
    nombre = models.CharField(max_length=150)
    categoria = models.CharField("categoría", max_length=80, blank=True,
                                 help_text="Para agrupar: anestesia, resinas, desechables, endodoncia...")
    unidad = models.CharField(max_length=40, default="unidad",
                              help_text="Cómo se cuenta: unidad, caja, carpule, jeringa, paquete...")
    minimo = models.DecimalField(
        "mínimo", max_digits=10, decimal_places=2, default=CERO, validators=[MinValueValidator(CERO)],
        help_text="Cuando quede esta cantidad o menos, el programa avisa que hay que comprar. 0 = sin aviso.")
    existencia = models.DecimalField(max_digits=10, decimal_places=2, default=CERO, editable=False)
    proveedor = models.CharField("dónde se compra", max_length=120, blank=True)
    costo = models.DecimalField("último costo por unidad (USD)", max_digits=12, decimal_places=2,
                                null=True, blank=True, validators=[MinValueValidator(CERO)])
    vence = models.DateField("próximo vencimiento", null=True, blank=True,
                             help_text="Fecha del lote que vence primero. Avisa 30 días antes.")
    activo = models.BooleanField(default=True, help_text="Desmárcalo si ya no se usa: deja de aparecer y de avisar.")
    notas = models.TextField(blank=True)

    objects = MaterialQuerySet.as_manager()

    class Meta:
        verbose_name = "material del inventario"
        verbose_name_plural = "materiales del inventario"
        ordering = ["nombre"]
        indexes = [models.Index(fields=["activo", "nombre"])]

    def __str__(self):
        return self.nombre

    @property
    def bajo_minimo(self):
        return self.activo and self.minimo > 0 and self.existencia <= self.minimo

    @property
    def agotado(self):
        return self.existencia <= 0

    @property
    def faltan(self):
        """Cuánto falta para volver a tener el mínimo (al menos 1 si está justo en el mínimo)."""
        if not self.bajo_minimo:
            return CERO
        return max(self.minimo - self.existencia, CERO) or Decimal("1")

    @property
    def por_vencer(self):
        if not (self.vence and self.existencia > 0):
            return False
        return self.vence <= timezone.localdate() + timedelta(days=DIAS_AVISO_VENCE)

    @property
    def vencido(self):
        return bool(self.vence and self.existencia > 0 and self.vence < timezone.localdate())

    def recalcular(self):
        total = self.movimientos.vigentes().aggregate(t=Sum("cantidad"))["t"] or CERO
        Material.objects.filter(pk=self.pk).update(existencia=total)
        self.existencia = total


class TipoMovimiento(models.TextChoices):
    ENTRADA = "entrada", "Entrada (compra)"
    SALIDA = "salida", "Salida (uso)"
    AJUSTE = "ajuste", "Ajuste por conteo"


class Movimiento(Anulable):
    """Entrada, salida o ajuste de un material. `cantidad` lleva signo: + entra, - sale."""

    material = models.ForeignKey(Material, on_delete=models.PROTECT, related_name="movimientos")
    tipo = models.CharField(max_length=10, choices=TipoMovimiento.choices)
    cantidad = models.DecimalField(max_digits=10, decimal_places=2)
    fecha = models.DateField(default=timezone.localdate)
    costo = models.DecimalField("costo por unidad (USD)", max_digits=12, decimal_places=2, null=True, blank=True)
    vence = models.DateField("vence", null=True, blank=True)
    usado_por = models.ForeignKey(settings.AUTH_USER_MODEL, verbose_name="quién lo usó", on_delete=models.PROTECT,
                                  related_name="+", null=True, blank=True)
    nota = models.CharField(max_length=200, blank=True)

    class Meta:
        verbose_name = "movimiento de inventario"
        verbose_name_plural = "movimientos de inventario"
        ordering = ["-fecha", "-creado_en"]
        indexes = [models.Index(fields=["material", "fecha"])]

    def __str__(self):
        return f"{self.get_tipo_display()} · {self.material} · {self.cantidad}"

    @property
    def cantidad_abs(self):
        return abs(self.cantidad)

    @transaction.atomic
    def save(self, *args, **kwargs):
        nuevo = self._state.adding
        if nuevo:
            # Bloquea el material para que dos salidas a la vez no dejen la existencia en negativo.
            material = Material.objects.select_for_update().get(pk=self.material_id)
            if self.tipo == TipoMovimiento.SALIDA and material.existencia + self.cantidad < 0:
                raise ValidationError(
                    f"Solo quedan {material.existencia.normalize():f} {material.unidad} de {material}.")
        super().save(*args, **kwargs)
        material = self.material
        material.recalcular()
        if nuevo and self.tipo == TipoMovimiento.ENTRADA:
            cambios = []
            if self.costo is not None:
                material.costo = self.costo
                cambios.append("costo")
            if self.vence and (material.vence is None or self.vence < material.vence
                               or material.existencia == self.cantidad):
                material.vence = self.vence
                cambios.append("vence")
            if cambios:
                material.save(update_fields=cambios)

    @transaction.atomic
    def anular(self, usuario, motivo):
        if self.cantidad > 0 and self.material.existencia - self.cantidad < 0:
            raise ValidationError("No se puede anular: dejaría la existencia en negativo. "
                                  "Anula primero las salidas posteriores o haz un ajuste por conteo.")
        super().anular(usuario, motivo)
        self.material.recalcular()
