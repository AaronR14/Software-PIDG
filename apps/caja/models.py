from decimal import ROUND_HALF_UP, Decimal

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
from django.db import models
from django.utils import timezone

from apps.cuentas.mixins import Anulable

CENT = Decimal("0.01")


class MedioPago(models.TextChoices):
    EFECTIVO = "efectivo", "Efectivo en dólares"
    EFECTIVO_BS = "efectivo_bs", "Efectivo en bolívares"
    PAGO_MOVIL = "pago_movil", "Pago móvil"
    TRANSFERENCIA = "transferencia", "Transferencia en bolívares"
    PUNTO_VENTA = "punto_venta", "Punto de venta"
    ZELLE = "zelle", "Zelle"
    OTRO = "otro", "Otro"


# Medios que entran en bolívares: se registra el monto en Bs y la tasa del día,
# y el sistema calcula los dólares que se abonan a la cuenta del paciente.
MEDIOS_EN_BS = (MedioPago.EFECTIVO_BS, MedioPago.PAGO_MOVIL, MedioPago.TRANSFERENCIA, MedioPago.PUNTO_VENTA)


def caja_cerrada(dia):
    return CierreCaja.objects.vigentes().filter(fecha=dia).exists()


class Pago(Anulable):
    """Pago recibido de un paciente. No se borra: se anula con motivo.

    `monto` siempre está en la moneda del consultorio (divisas, «USD») y es lo
    que baja el saldo. Si el pago entró en bolívares, `monto_bs` y `tasa` guardan
    lo que entró de verdad y con qué tasa se convirtió. La tasa que se propone es
    la oficial EURO del BCV (pedido de Aaron): monto en divisas × tasa = Bs.
    """

    paciente = models.ForeignKey("pacientes.Paciente", on_delete=models.PROTECT, related_name="pagos")
    plan = models.ForeignKey(
        "clinica.PlanTratamiento", on_delete=models.PROTECT, related_name="pagos", null=True, blank=True
    )
    cita = models.ForeignKey("agenda.Cita", on_delete=models.PROTECT, related_name="pagos", null=True, blank=True)
    odontologo = models.ForeignKey(
        settings.AUTH_USER_MODEL, verbose_name="odontólogo", on_delete=models.PROTECT,
        related_name="pagos_atribuidos", null=True, blank=True,
        help_text="A quién se le suma este cobro en la caja del día.",
    )
    fecha = models.DateTimeField(default=timezone.now)
    monto = models.DecimalField(
        "monto (USD)", max_digits=12, decimal_places=2, validators=[MinValueValidator(Decimal("0.01"))]
    )
    medio = models.CharField("medio de pago", max_length=20, choices=MedioPago.choices, default=MedioPago.EFECTIVO)
    monto_bs = models.DecimalField(
        "monto en bolívares", max_digits=16, decimal_places=2, null=True, blank=True,
        validators=[MinValueValidator(Decimal("0.01"))],
    )
    tasa = models.DecimalField(
        "tasa (Bs por divisa)", max_digits=14, decimal_places=4, null=True, blank=True,
        validators=[MinValueValidator(Decimal("0.0001"))],
    )
    referencia = models.CharField(max_length=100, blank=True, help_text="N.º de transferencia, comprobante, etc.")
    notas = models.TextField(blank=True)
    porcentaje_clinica = models.DecimalField(
        "porcentaje para la clínica", max_digits=5, decimal_places=2, null=True, blank=True, editable=False,
        help_text="Porcentaje del odontólogo vigente al cobrar. Cambiarlo después no altera pagos pasados.",
    )

    class Meta:
        ordering = ["-fecha"]
        indexes = [models.Index(fields=["fecha"])]

    def __str__(self):
        return f"{self.paciente} · {self.monto} · {self.fecha:%d/%m/%Y}"

    @property
    def numero(self):
        """Número del recibo: el id del pago, con ceros a la izquierda."""
        return f"{self.pk:06d}" if self.pk else ""

    @property
    def parte_clinica(self):
        if self.porcentaje_clinica is None:
            return None
        return (self.monto * self.porcentaje_clinica / 100).quantize(CENT, ROUND_HALF_UP)

    @property
    def parte_odontologo(self):
        parte = self.parte_clinica
        return None if parte is None else self.monto - parte

    @property
    def en_bolivares(self):
        return self.medio in MEDIOS_EN_BS

    @property
    def dia(self):
        return timezone.localdate(self.fecha)

    def clean(self):
        if self.plan_id and self.paciente_id and self.plan.paciente_id != self.paciente_id:
            raise ValidationError({"plan": "El plan es de otro paciente."})
        if self.en_bolivares:
            if not self.tasa:
                raise ValidationError({"tasa": "Indica la tasa del día para un pago en bolívares."})
            if self.monto_bs:
                self.monto = (self.monto_bs / self.tasa).quantize(CENT, ROUND_HALF_UP)
            elif self.monto:
                self.monto_bs = (self.monto * self.tasa).quantize(CENT, ROUND_HALF_UP)
            else:
                raise ValidationError({"monto_bs": "Indica el monto en bolívares o en dólares."})
            if self.monto < CENT:
                raise ValidationError({"monto_bs": "El monto es demasiado pequeño para esa tasa."})
        else:
            self.monto_bs = None
            self.tasa = None

    def save(self, *args, **kwargs):
        if self._state.adding and caja_cerrada(self.dia):
            raise ValidationError("La caja de ese día ya está cerrada. Reábrela para registrar el pago.")
        if self._state.adding:
            self.porcentaje_clinica = self.odontologo.porcentaje_clinica if self.odontologo_id else None
        super().save(*args, **kwargs)

    def anular(self, usuario, motivo):
        if caja_cerrada(self.dia):
            raise ValidationError("La caja de ese día ya está cerrada. Reábrela para anular el pago.")
        super().anular(usuario, motivo)


class CierreCaja(Anulable):
    """Cierre de la caja de un día: guarda los totales y el efectivo contado.

    Mientras haya un cierre vigente no se registran ni anulan pagos de ese día.
    Para corregir algo se reabre (se anula el cierre con motivo) y se cierra de nuevo.
    """

    fecha = models.DateField()
    efectivo_usd_contado = models.DecimalField("efectivo en dólares contado", max_digits=12, decimal_places=2)
    efectivo_bs_contado = models.DecimalField("efectivo en bolívares contado", max_digits=16, decimal_places=2)
    resumen = models.JSONField(default=dict, editable=False)
    notas = models.TextField(blank=True)

    class Meta:
        verbose_name = "cierre de caja"
        verbose_name_plural = "cierres de caja"
        ordering = ["-fecha", "-creado_en"]

    def __str__(self):
        return f"Cierre del {self.fecha:%d/%m/%Y}"

    def save(self, *args, **kwargs):
        if self._state.adding and caja_cerrada(self.fecha):
            raise ValidationError("La caja de ese día ya está cerrada.")
        super().save(*args, **kwargs)

    @property
    def diferencia_usd(self):
        return self.efectivo_usd_contado - Decimal(self.resumen.get("efectivo_usd_esperado", "0"))

    @property
    def diferencia_bs(self):
        return self.efectivo_bs_contado - Decimal(self.resumen.get("efectivo_bs_esperado", "0"))


class AplicacionPago(models.Model):
    """Parte de un pago que paga un tratamiento del plan.

    Un pago puede repartirse entre varios tratamientos. Lo que no se aplica a
    ninguno queda como saldo a favor del paciente y se puede aplicar después
    («Usar saldo a favor»): en ese caso la aplicación sale del pago viejo y
    `junto_con` guarda el cobro en que se aplicó, para mostrarlo en su recibo.

    Si el pago se anula, sus aplicaciones dejan de contar. Si el tratamiento se
    anula, lo aplicado vuelve al saldo a favor.
    """

    pago = models.ForeignKey(Pago, on_delete=models.PROTECT, related_name="aplicaciones")
    item = models.ForeignKey("clinica.ItemPlan", verbose_name="tratamiento", on_delete=models.PROTECT,
                             related_name="aplicaciones")
    monto = models.DecimalField(
        "monto (USD)", max_digits=12, decimal_places=2, validators=[MinValueValidator(Decimal("0.01"))]
    )
    junto_con = models.ForeignKey(
        Pago, on_delete=models.PROTECT, related_name="saldo_aplicado", null=True, blank=True,
        help_text="Cobro en el que se usó este saldo a favor (si salió de un pago anterior).",
    )
    creado_en = models.DateTimeField(default=timezone.now, editable=False)
    creado_por = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+",
                                   null=True, blank=True, editable=False)

    class Meta:
        verbose_name = "pago de tratamiento"
        verbose_name_plural = "pagos de tratamientos"
        ordering = ["creado_en", "id"]

    def __str__(self):
        return f"{self.item} · {self.monto}"


class OrigenTasa(models.TextChoices):
    BCV = "bcv", "BCV (automática)"
    MANUAL = "manual", "Escrita a mano"


class TasaCambio(models.Model):
    """Tasa oficial del BCV para una fecha valor: bolívares por cada euro (y por dólar, de referencia).

    El programa la descarga sola de bcv.org.ve (ver `tasa_bcv.py`). Si la descarga
    falla, o hay que corregirla, el administrador la escribe a mano. Una tasa
    escrita a mano nunca la pisa la descarga automática.
    """

    fecha = models.DateField("fecha valor", unique=True,
                             help_text="Día en que rige la tasa, como la publica el BCV.")
    euro = models.DecimalField("Bs por euro", max_digits=18, decimal_places=8,
                               validators=[MinValueValidator(Decimal("0.0001"))])
    dolar = models.DecimalField("Bs por dólar", max_digits=18, decimal_places=8, null=True, blank=True,
                                validators=[MinValueValidator(Decimal("0.0001"))])
    origen = models.CharField(max_length=10, choices=OrigenTasa.choices, default=OrigenTasa.BCV)
    nota = models.CharField(max_length=200, blank=True)
    actualizada_en = models.DateTimeField(auto_now=True)
    actualizada_por = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+",
                                        null=True, blank=True, editable=False)

    class Meta:
        verbose_name = "tasa del BCV"
        verbose_name_plural = "tasas del BCV"
        ordering = ["-fecha"]

    def __str__(self):
        return f"{self.fecha:%d/%m/%Y} · EUR {self.euro}"

    @property
    def para_cobrar(self):
        """La tasa con 4 decimales, como se guarda en cada pago."""
        return self.euro.quantize(Decimal("0.0001"), ROUND_HALF_UP)
