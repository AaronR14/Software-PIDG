"""Órdenes de trabajo para el laboratorio dental (coronas, prótesis, placas…).

Una orden se crea desde la ficha del paciente (o desde un tratamiento del
plan), se imprime en PDF para que viaje con el trabajo y se sigue por estados:
por enviar → enviada → en prueba (si vuelve para probar) → recibida → colocada.

El costo del laboratorio no se le cobra aparte al paciente (va incluido en el
precio del tratamiento), pero en la liquidación se resta de lo cobrado por el
odontólogo antes de repartir con la clínica, igual que los materiales de casa
dental. Entra en el período por la fecha en que se recibió el trabajo.
"""

from decimal import Decimal

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
from django.db import models
from django.utils import timezone

from apps.clinica import fdi
from apps.cuentas.mixins import Anulable, Auditado


class Laboratorio(Auditado):
    """Laboratorio dental con el que trabaja el consultorio. La lista la edita cualquier usuario."""

    nombre = models.CharField(max_length=120, unique=True)
    contacto = models.CharField("persona de contacto", max_length=120, blank=True)
    telefono = models.CharField("teléfono", max_length=40, blank=True)
    correo = models.EmailField(blank=True)
    direccion = models.CharField("dirección", max_length=255, blank=True)
    dias_habituales = models.PositiveSmallIntegerField(
        "días que suele tardar", null=True, blank=True,
        help_text="Para proponer la fecha de entrega al crear una orden.",
    )
    notas = models.TextField(blank=True, help_text="Horario de retiro, cuentas para pagar, etc.")
    activo = models.BooleanField(default=True, help_text="Desmarca para dejar de ofrecerlo.")

    class Meta:
        verbose_name = "laboratorio"
        verbose_name_plural = "laboratorios"
        ordering = ["nombre"]

    def __str__(self):
        return self.nombre


class Estado(models.TextChoices):
    POR_ENVIAR = "por_enviar", "Por enviar"
    ENVIADA = "enviada", "En el laboratorio"
    PRUEBA = "prueba", "En prueba"
    RECIBIDA = "recibida", "Por colocar"
    COLOCADA = "colocada", "Colocada"


PENDIENTES = (Estado.POR_ENVIAR, Estado.ENVIADA, Estado.PRUEBA, Estado.RECIBIDA)
EN_LABORATORIO = (Estado.ENVIADA,)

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


class OrdenLaboratorio(Anulable):
    paciente = models.ForeignKey("pacientes.Paciente", on_delete=models.PROTECT, related_name="ordenes_laboratorio")
    odontologo = models.ForeignKey(
        settings.AUTH_USER_MODEL, verbose_name="odontólogo", on_delete=models.PROTECT,
        related_name="ordenes_laboratorio",
        help_text="Quien hace el tratamiento: a quien se le resta el costo en la liquidación.",
    )
    laboratorio = models.ForeignKey(Laboratorio, on_delete=models.PROTECT, related_name="ordenes")
    item_plan = models.ForeignKey(
        "clinica.ItemPlan", verbose_name="tratamiento del plan", on_delete=models.PROTECT,
        related_name="ordenes_laboratorio", null=True, blank=True,
    )
    trabajo = models.CharField(max_length=150, help_text="Ej.: Corona de zirconio.")
    dientes = models.CharField(max_length=120, blank=True, help_text="FDI separados por coma. Vacío = no aplica.")
    material = models.CharField(max_length=100, blank=True)
    color = models.CharField(max_length=40, blank=True, help_text="Ej.: A2 (guía VITA). Puedes anotar cervical/incisal.")
    adjuntos = models.JSONField("se envía", default=list, blank=True)
    instrucciones = models.TextField(blank=True)

    estado = models.CharField(max_length=12, choices=Estado.choices, default=Estado.POR_ENVIAR)
    fecha_orden = models.DateField("fecha de la orden", default=timezone.localdate)
    fecha_envio = models.DateField("enviada el", null=True, blank=True)
    entrega_fecha = models.DateField("entregar el", null=True, blank=True,
                                     help_text="Cuándo debe estar de vuelta en el consultorio.")
    entrega_hora = models.TimeField("a las", null=True, blank=True)
    fecha_recibida = models.DateField("recibida el", null=True, blank=True)
    fecha_colocada = models.DateField("colocada el", null=True, blank=True)

    costo = models.DecimalField(
        "costo del laboratorio (USD)", max_digits=12, decimal_places=2, null=True, blank=True,
        validators=[MinValueValidator(Decimal("0"))],
        help_text="Lo que cobra el laboratorio. Puedes cargarlo después, cuando llegue la factura.",
    )
    restar_en_liquidacion = models.BooleanField(
        "restar al odontólogo en la liquidación", default=True,
        help_text="Se resta de lo cobrado antes de repartir con la clínica, como los materiales de casa dental.",
    )
    porcentaje_clinica = models.DecimalField(
        "porcentaje para la clínica", max_digits=5, decimal_places=2, null=True, blank=True, editable=False,
    )
    pagada_laboratorio = models.DateField("pagada al laboratorio el", null=True, blank=True)

    class Meta:
        verbose_name = "orden de laboratorio"
        verbose_name_plural = "órdenes de laboratorio"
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
        if self.porcentaje_clinica is None and self.costo is not None and self.odontologo_id:
            self.porcentaje_clinica = self.odontologo.porcentaje_clinica
            if kwargs.get("update_fields") is not None:
                kwargs["update_fields"] = set(kwargs["update_fields"]) | {"porcentaje_clinica"}
        super().save(*args, **kwargs)

    # ------------------------------------------------------------- estado

    @property
    def lista_dientes(self):
        return lista_dientes(self.dientes)

    @property
    def nombres_adjuntos(self):
        nombres = dict(ADJUNTOS)
        return [nombres.get(a, a) for a in self.adjuntos or []]

    @property
    def pendiente(self):
        return not self.anulado and self.estado in PENDIENTES

    @property
    def atrasada(self):
        """El laboratorio no la ha devuelto y ya pasó la fecha de entrega."""
        return (not self.anulado and self.estado == Estado.ENVIADA and self.entrega_fecha is not None
                and self.entrega_fecha < timezone.localdate())

    @property
    def vence_hoy(self):
        return (not self.anulado and self.estado == Estado.ENVIADA and self.entrega_fecha == timezone.localdate())

    @property
    def cuenta_en_liquidacion(self):
        return (not self.anulado and self.restar_en_liquidacion and self.costo
                and self.fecha_recibida is not None)

    def siguientes(self):
        """Pasos que se ofrecen desde el estado actual: [(estado, texto del botón)]."""
        return {
            Estado.POR_ENVIAR: [(Estado.ENVIADA, "Marcar enviada")],
            Estado.ENVIADA: [(Estado.RECIBIDA, "Llegó terminada"), (Estado.PRUEBA, "Llegó para prueba")],
            Estado.PRUEBA: [(Estado.ENVIADA, "Devolver al laboratorio"), (Estado.RECIBIDA, "Quedó terminada")],
            Estado.RECIBIDA: [(Estado.COLOCADA, "Marcar colocada"), (Estado.ENVIADA, "Devolver al laboratorio")],
            Estado.COLOCADA: [],
        }[self.estado]

    def cambiar_estado(self, nuevo, usuario, nota="", fecha=None):
        if self.anulado:
            raise ValidationError("La orden está anulada.")
        if nuevo not in dict(self.siguientes()):
            raise ValidationError("Ese cambio de estado no corresponde.")
        fecha = fecha or timezone.localdate()
        campos = {"estado"}
        if nuevo == Estado.ENVIADA and (self.fecha_envio is None or self.estado == Estado.POR_ENVIAR):
            self.fecha_envio = fecha
            campos.add("fecha_envio")
        if nuevo == Estado.RECIBIDA and self.fecha_recibida is None:
            self.fecha_recibida = fecha
            campos.add("fecha_recibida")
        if nuevo == Estado.COLOCADA:
            self.fecha_colocada = fecha
            campos.add("fecha_colocada")
        anterior = self.estado
        self.estado = nuevo
        self.save(update_fields=campos)
        MovimientoOrden.objects.create(orden=self, de=anterior, a=nuevo, fecha=fecha, nota=nota.strip(),
                                       creado_por=usuario)


class MovimientoOrden(Auditado):
    """Historial de la orden: cada envío, prueba, regreso y colocación. Solo se agrega."""

    orden = models.ForeignKey(OrdenLaboratorio, on_delete=models.PROTECT, related_name="movimientos")
    de = models.CharField(max_length=12, choices=Estado.choices, blank=True)
    a = models.CharField(max_length=12, choices=Estado.choices)
    fecha = models.DateField(default=timezone.localdate)
    nota = models.CharField(max_length=250, blank=True)

    class Meta:
        verbose_name = "movimiento de la orden"
        verbose_name_plural = "movimientos de la orden"
        ordering = ["creado_en", "id"]

    def __str__(self):
        return f"{self.get_a_display()} · {self.fecha:%d/%m/%Y}"
