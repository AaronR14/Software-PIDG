"""Modelos clínicos: catálogo, planes, ítems, evoluciones, odontograma y archivos.

Nada clínico se borra. Evoluciones, registros del odontograma, ítems y
archivos heredan de `Anulable`: se anulan con motivo, usuario y fecha.
"""

from datetime import datetime, time, timedelta
from decimal import Decimal

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import Q
from django.utils import timezone

from apps.cuentas.mixins import Anulable, AnulableQuerySet, Auditado

from . import campos_ficha, fdi

CERO = Decimal("0")
DINERO = dict(max_digits=12, decimal_places=2, validators=[MinValueValidator(CERO)])


def validar_diente(valor):
    if valor is not None and valor not in fdi.DIENTES_VALIDOS:
        raise ValidationError(f"{valor} no es un diente FDI válido.")


def validar_caras(valor):
    try:
        fdi.normalizar_caras(valor)
    except ValueError as e:
        raise ValidationError(str(e))


# ---------------------------------------------------------------- catálogo


class Prestacion(Auditado):
    """Catálogo de prestaciones con su precio de lista (base de los presupuestos)."""

    codigo = models.CharField("código", max_length=20, unique=True, blank=True, null=True)
    nombre = models.CharField(max_length=150)
    categoria = models.CharField("categoría", max_length=80, blank=True)
    precio = models.DecimalField(**DINERO)
    por_diente = models.BooleanField(
        default=True, help_text="Desmarca si se cobra por boca completa (p. ej. limpieza)."
    )
    activo = models.BooleanField(default=True)

    class Meta:
        verbose_name = "prestación"
        verbose_name_plural = "prestaciones"
        ordering = ["categoria", "nombre"]

    def __str__(self):
        return self.nombre


# ------------------------------------------------ antecedentes y examen


def _texto_de(campo, datos):
    """Valor legible de un campo de la ficha, o "" si está vacío."""
    valor = datos.get(campo.clave)
    if campo.tipo == campos_ficha.SI_NO:
        detalle = (datos.get(f"{campo.clave}_detalle") or "").strip()
        if valor == "si":
            return f"Sí. {detalle}".strip() if detalle else "Sí"
        if valor == "no":
            return "No"
        return detalle
    if valor in (None, ""):
        return ""
    return str(valor)


class FichaConDatos(models.Model):
    """Base de antecedentes y examen: los campos viven en `datos` (JSON).

    Así los campos se ajustan en `campos_ficha.py` sin migraciones. Lo que se
    guardó con una clave que luego se quita no se pierde: sigue en `datos`.
    """

    SECCIONES = []

    datos = models.JSONField(default=dict, blank=True)

    class Meta:
        abstract = True

    def secciones_con_valores(self):
        """[(titulo, [(etiqueta, texto), ...]), ...] solo con lo que tiene valor."""
        salida = []
        for seccion in self.SECCIONES:
            filas = [(c.etiqueta, t) for c in seccion.campos if (t := _texto_de(c, self.datos))]
            if filas:
                salida.append((seccion.titulo, filas))
        return salida

    def alertas(self):
        """Datos marcados con `alerta=True` que el odontólogo debe ver antes de atender."""
        salida = []
        for seccion in self.SECCIONES:
            for c in seccion.campos:
                if not c.alerta:
                    continue
                valor = self.datos.get(c.clave)
                if c.tipo == campos_ficha.SI_NO:
                    if valor == "si":
                        detalle = (self.datos.get(f"{c.clave}_detalle") or "").strip()
                        salida.append(f"{c.etiqueta}: {detalle}" if detalle else c.etiqueta)
                elif valor not in (None, ""):
                    salida.append(f"{c.etiqueta}: {valor}")
        return salida


class AntecedentesQuerySet(models.QuerySet):
    def delete(self):
        raise ValidationError("Los antecedentes no se borran: cada cambio queda como una versión nueva.")


class Antecedentes(FichaConDatos, Auditado):
    """Anamnesis: motivo de consulta, antecedentes médicos, alergias, medicamentos y hábitos.

    Nunca se edita una fila: cada vez que se guardan los antecedentes se crea
    una versión nueva, y la vigente es la más reciente. Así queda la historia
    de qué se sabía del paciente en cada fecha.
    """

    SECCIONES = campos_ficha.ANTECEDENTES

    paciente = models.ForeignKey("pacientes.Paciente", on_delete=models.PROTECT, related_name="antecedentes")

    objects = AntecedentesQuerySet.as_manager()

    class Meta:
        verbose_name = "antecedentes"
        verbose_name_plural = "antecedentes"
        ordering = ["-creado_en", "-id"]
        get_latest_by = ["creado_en", "id"]

    def __str__(self):
        return f"Antecedentes de {self.paciente} · {timezone.localtime(self.creado_en):%d/%m/%Y %H:%M}"

    def save(self, *args, **kwargs):
        if self.pk:
            raise ValidationError("Los antecedentes no se editan: guarda una versión nueva.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("Los antecedentes no se borran: cada cambio queda como una versión nueva.")

    @classmethod
    def vigentes_de(cls, paciente):
        return cls.objects.filter(paciente=paciente).order_by("-creado_en", "-id").first()


class ExamenClinico(FichaConDatos, Anulable):
    """Examen extra e intraoral, oclusión y diagnóstico de una fecha.

    Puede haber varios (examen inicial, controles). Se anulan, no se borran.
    """

    SECCIONES = campos_ficha.EXAMEN

    paciente = models.ForeignKey("pacientes.Paciente", on_delete=models.PROTECT, related_name="examenes")
    profesional = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="examenes")
    fecha = models.DateField(default=timezone.localdate)

    class Meta:
        verbose_name = "examen clínico"
        verbose_name_plural = "exámenes clínicos"
        ordering = ["-fecha", "-creado_en"]

    def __str__(self):
        return f"Examen de {self.paciente} · {self.fecha:%d/%m/%Y}"


# ------------------------------------------------------- plan de tratamiento


class TipoPlan(models.TextChoices):
    PRIMARIO = "primario", "Primario"
    ALTERNATIVO = "alternativo", "Alternativo"


class EstadoPlan(models.TextChoices):
    BORRADOR = "borrador", "Borrador"
    PRESENTADO = "presentado", "Presentado"
    ACEPTADO = "aceptado", "Aceptado"
    EN_CURSO = "en_curso", "En curso"
    TERMINADO = "terminado", "Terminado"
    NO_ACEPTADO = "no_aceptado", "No aceptado"


class PlanTratamiento(Auditado):
    """Une lo clínico con lo que se cobra: de él cuelgan citas, ítems y pagos.

    Un presupuesto no aceptado no se borra: queda como alternativo o
    "no aceptado" para retomarlo.
    """

    paciente = models.ForeignKey("pacientes.Paciente", on_delete=models.PROTECT, related_name="planes")
    nombre = models.CharField(max_length=150, default="Plan de tratamiento")
    tipo = models.CharField(max_length=12, choices=TipoPlan.choices, default=TipoPlan.PRIMARIO)
    estado = models.CharField(max_length=12, choices=EstadoPlan.choices, default=EstadoPlan.BORRADOR)
    profesional = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="planes", null=True, blank=True
    )
    descuento_total = models.DecimalField("descuento sobre el total", default=CERO, **DINERO)
    notas = models.TextField(blank=True)
    aceptado_en = models.DateTimeField(null=True, blank=True)
    cerrado_en = models.DateTimeField(null=True, blank=True)

    class Meta:
        verbose_name = "plan de tratamiento"
        verbose_name_plural = "planes de tratamiento"
        ordering = ["-creado_en"]

    def __str__(self):
        return f"{self.nombre} · {self.paciente}"

    def items_vigentes(self):
        return self.items.vigentes()

    @property
    def subtotal(self):
        return sum((i.total for i in self.items_vigentes()), CERO)

    @property
    def total(self):
        return max(self.subtotal - self.descuento_total, CERO)

    @property
    def total_realizado(self):
        return sum((i.total for i in self.items_vigentes().filter(estado=EstadoItem.REALIZADO)), CERO)


class EstadoItem(models.TextChoices):
    PENDIENTE = "pendiente", "Pendiente"
    REALIZADO = "realizado", "Realizado"


class ItemPlan(Anulable):
    """Una prestación dentro de un plan: por diente, caras o boca completa."""

    plan = models.ForeignKey(PlanTratamiento, on_delete=models.PROTECT, related_name="items")
    prestacion = models.ForeignKey(Prestacion, on_delete=models.PROTECT, related_name="items")
    fase = models.PositiveSmallIntegerField(default=1, help_text="Sección o fase del plan (1, 2, 3…).")
    diente = models.PositiveSmallIntegerField(
        null=True, blank=True, validators=[validar_diente], help_text="FDI. Vacío = boca completa."
    )
    caras = models.CharField(max_length=5, blank=True, validators=[validar_caras], help_text="Letras M, O, D, V, L.")
    cantidad = models.PositiveSmallIntegerField(default=1)
    precio_unitario = models.DecimalField(blank=True, help_text="Vacío = precio de lista.", **DINERO)
    descuento = models.DecimalField(default=CERO, **DINERO)
    estado = models.CharField(max_length=10, choices=EstadoItem.choices, default=EstadoItem.PENDIENTE)
    evolucion = models.ForeignKey(
        "Evolucion", on_delete=models.PROTECT, related_name="items_realizados", null=True, blank=True,
        help_text="Sesión en la que se realizó.",
    )
    orden = models.PositiveSmallIntegerField(default=0)

    class Meta:
        verbose_name = "ítem del plan"
        verbose_name_plural = "ítems del plan"
        ordering = ["fase", "orden", "id"]

    def __str__(self):
        donde = f" {self.diente}{self.caras}" if self.diente else ""
        return f"{self.prestacion}{donde}"

    @property
    def total(self):
        return max(self.precio_unitario * self.cantidad - self.descuento, CERO)

    def clean(self):
        if self.caras:
            self.caras = fdi.normalizar_caras(self.caras)
            if not self.diente:
                raise ValidationError({"caras": "Indica el diente para marcar caras."})

    def save(self, *args, **kwargs):
        if self.precio_unitario is None and self.prestacion_id:
            self.precio_unitario = self.prestacion.precio
        super().save(*args, **kwargs)


# ------------------------------------------------------------- evoluciones


class Evolucion(Anulable):
    """Lo que se hizo en una sesión. Puede marcar ítems del plan como realizados."""

    paciente = models.ForeignKey("pacientes.Paciente", on_delete=models.PROTECT, related_name="evoluciones")
    cita = models.ForeignKey("agenda.Cita", on_delete=models.PROTECT, related_name="evoluciones", null=True, blank=True)
    plan = models.ForeignKey(
        PlanTratamiento, on_delete=models.PROTECT, related_name="evoluciones", null=True, blank=True
    )
    profesional = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="evoluciones")
    fecha = models.DateTimeField(default=timezone.now)
    texto = models.TextField("evolución")

    class Meta:
        verbose_name = "evolución"
        verbose_name_plural = "evoluciones"
        ordering = ["-fecha"]

    def __str__(self):
        return f"{self.paciente} · {self.fecha:%d/%m/%Y}"


# ------------------------------------------------------------- odontograma


class TipoRegistro(models.TextChoices):
    DIAGNOSTICO = "diagnostico", "Diagnóstico / hallazgo"
    REALIZADO = "realizado", "Tratamiento realizado"
    EXISTENTE = "existente", "Tratamiento previo (de otro lugar)"


class OdontogramaQuerySet(AnulableQuerySet):
    def version_al(self, dia):
        """Estado del odontograma al final de `dia` (una versión por día).

        Incluye lo registrado hasta ese día que no estaba anulado todavía.
        """
        tz = timezone.get_current_timezone()
        corte = timezone.make_aware(datetime.combine(dia + timedelta(days=1), time.min), tz)
        return self.filter(creado_en__lt=corte).filter(Q(anulado=False) | Q(anulado_en__gte=corte))

    def versiones(self):
        """Días en los que el odontograma cambió (alta o anulación), del más reciente al más antiguo."""
        dias = {timezone.localdate(f) for f in self.values_list("creado_en", flat=True)}
        dias |= {timezone.localdate(f) for f in self.exclude(anulado_en=None).values_list("anulado_en", flat=True)}
        return sorted(dias, reverse=True)


class RegistroOdontograma(Anulable):
    """Una marca en un diente (y opcionalmente en sus caras).

    El odontograma de un paciente es la suma de sus registros vigentes. Nunca
    se edita ni borra un registro: se anula y se crea otro. Las versiones
    salen de las fechas de alta y anulación (ver `version_al`).
    """

    paciente = models.ForeignKey("pacientes.Paciente", on_delete=models.PROTECT, related_name="odontograma")
    diente = models.PositiveSmallIntegerField(validators=[validar_diente])
    caras = models.CharField(max_length=5, blank=True, validators=[validar_caras], help_text="Vacío = diente completo.")
    tipo = models.CharField(max_length=12, choices=TipoRegistro.choices, default=TipoRegistro.DIAGNOSTICO)
    hallazgo = models.CharField(max_length=100, help_text="Caries, obturación, ausente, corona, endodoncia…")
    notas = models.TextField(blank=True)
    evolucion = models.ForeignKey(
        Evolucion, on_delete=models.PROTECT, related_name="registros_odontograma", null=True, blank=True,
        help_text="Sesión que originó la marca (un tratamiento realizado actualiza el diente).",
    )
    item_plan = models.ForeignKey(
        ItemPlan, on_delete=models.PROTECT, related_name="registros_odontograma", null=True, blank=True
    )

    objects = OdontogramaQuerySet.as_manager()

    class Meta:
        verbose_name = "registro del odontograma"
        verbose_name_plural = "registros del odontograma"
        ordering = ["diente", "creado_en"]
        indexes = [models.Index(fields=["paciente", "diente"])]

    def __str__(self):
        return f"{self.diente}{self.caras} · {self.hallazgo}"

    def clean(self):
        if self.caras:
            self.caras = fdi.normalizar_caras(self.caras)


# ---------------------------------------------------------------- archivos


def ruta_archivo(instancia, nombre):
    return f"pacientes/{instancia.paciente_id}/{timezone.now():%Y/%m}/{nombre}"


class TipoArchivo(models.TextChoices):
    RX = "rx", "Radiografía"
    FOTO = "foto", "Fotografía"
    DOCUMENTO = "documento", "Documento"


class Archivo(Anulable):
    """Rx, fotos y documentos del paciente. Se anulan, no se borran."""

    paciente = models.ForeignKey("pacientes.Paciente", on_delete=models.PROTECT, related_name="archivos")
    evolucion = models.ForeignKey(Evolucion, on_delete=models.PROTECT, related_name="archivos", null=True, blank=True)
    tipo = models.CharField(max_length=10, choices=TipoArchivo.choices, default=TipoArchivo.RX)
    archivo = models.FileField(upload_to=ruta_archivo)
    descripcion = models.CharField("descripción", max_length=200, blank=True)

    class Meta:
        ordering = ["-creado_en"]

    def __str__(self):
        return self.descripcion or self.archivo.name
