"""Gastos del consultorio: alquiler, servicios, sueldos, insumos, técnico...

Como los pagos, `monto` está siempre en divisas («USD») y, si el gasto se pagó
en bolívares, `monto_bs` y `tasa` guardan lo que salió de verdad y con qué tasa
(la EURO del BCV por defecto). Si salió del efectivo de la caja del día
(`de_caja`), se resta de lo esperado al cerrar esa caja.

Los materiales de casa dental NO se anotan aquí: ya se restan en la
liquidación de cada odontólogo.
"""

import uuid
from decimal import ROUND_HALF_UP, Decimal

from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
from django.db import models
from django.utils import timezone

from apps.caja.models import CENT, MEDIOS_EN_BS, MedioPago, caja_cerrada
from apps.cuentas.mixins import Anulable

MEDIOS_EFECTIVO = (MedioPago.EFECTIVO, MedioPago.EFECTIVO_BS)

CATEGORIAS_INICIALES = [
    "Alquiler y condominio",
    "Servicios (luz, agua, internet, teléfono)",
    "Sueldos y honorarios",
    "Materiales e insumos",
    "Técnico dental",
    "Equipos y mantenimiento",
    "Limpieza y oficina",
    "Impuestos y trámites",
    "Publicidad",
    "Otros",
]
CATEGORIA_INSUMOS = "Materiales e insumos"


class CategoriaGasto(models.Model):
    nombre = models.CharField(max_length=80, unique=True)
    activa = models.BooleanField(default=True)

    class Meta:
        verbose_name = "categoría de gasto"
        verbose_name_plural = "categorías de gasto"
        ordering = ["nombre"]

    def __str__(self):
        return self.nombre


def ruta_comprobante(instancia, nombre):
    extension = nombre.rsplit(".", 1)[-1].lower() if "." in nombre else "bin"
    return f"gastos/{timezone.localdate():%Y/%m}/{uuid.uuid4().hex}.{extension}"


class Gasto(Anulable):
    fecha = models.DateField(default=timezone.localdate)
    categoria = models.ForeignKey(CategoriaGasto, verbose_name="categoría", on_delete=models.PROTECT,
                                  related_name="gastos")
    descripcion = models.CharField("qué se pagó", max_length=200)
    proveedor = models.CharField("a quién", max_length=120, blank=True)
    medio = models.CharField("cómo se pagó", max_length=20, choices=MedioPago.choices, default=MedioPago.EFECTIVO)
    monto = models.DecimalField("monto en divisas (USD)", max_digits=12, decimal_places=2, null=True, blank=True,
                                validators=[MinValueValidator(Decimal("0.01"))])
    monto_bs = models.DecimalField("monto en bolívares", max_digits=16, decimal_places=2, null=True, blank=True,
                                   validators=[MinValueValidator(Decimal("0.01"))])
    tasa = models.DecimalField(max_digits=18, decimal_places=8, null=True, blank=True,
                               validators=[MinValueValidator(Decimal("0.0001"))])
    de_caja = models.BooleanField(
        "salió del efectivo de la caja del día", default=False,
        help_text="Márcalo si se pagó con el efectivo de la gaveta: se resta de lo esperado al cerrar la caja.")
    referencia = models.CharField(max_length=100, blank=True, help_text="N.º de factura, transferencia, etc.")
    comprobante = models.FileField("factura o comprobante", upload_to=ruta_comprobante, blank=True,
                                   help_text="Foto o PDF de la factura (opcional).")
    movimiento = models.OneToOneField("inventario.Movimiento", on_delete=models.PROTECT, null=True, blank=True,
                                      related_name="gasto", editable=False)
    notas = models.TextField(blank=True)

    class Meta:
        verbose_name = "gasto"
        verbose_name_plural = "gastos"
        ordering = ["-fecha", "-creado_en"]
        indexes = [models.Index(fields=["fecha"])]

    def __str__(self):
        return f"{self.descripcion} · {self.monto} · {self.fecha:%d/%m/%Y}"

    @property
    def en_bolivares(self):
        return self.medio in MEDIOS_EN_BS

    def clean(self):
        if self.de_caja and self.medio not in MEDIOS_EFECTIVO:
            raise ValidationError({"de_caja": "Solo un gasto en efectivo sale de la caja del día."})
        if self.en_bolivares:
            if not self.tasa:
                raise ValidationError({"tasa": "Indica la tasa para un gasto en bolívares."})
            if self.monto_bs:
                self.monto = (self.monto_bs / self.tasa).quantize(CENT, ROUND_HALF_UP)
            elif self.monto:
                self.monto_bs = (self.monto * self.tasa).quantize(CENT, ROUND_HALF_UP)
            else:
                raise ValidationError({"monto_bs": "Indica el monto en bolívares o en divisas."})
            if self.monto < CENT:
                raise ValidationError({"monto_bs": "El monto es demasiado pequeño para esa tasa."})
        else:
            if not self.monto:
                raise ValidationError({"monto": "Indica el monto."})
            self.monto_bs = None
            self.tasa = None

    def save(self, *args, **kwargs):
        if self._state.adding and self.de_caja and caja_cerrada(self.fecha):
            raise ValidationError("La caja de ese día ya está cerrada. Reábrela para anotar una salida de efectivo.")
        super().save(*args, **kwargs)

    def anular(self, usuario, motivo):
        if self.de_caja and caja_cerrada(self.fecha):
            raise ValidationError("La caja de ese día ya está cerrada. Reábrela para anular esta salida de efectivo.")
        super().anular(usuario, motivo)
