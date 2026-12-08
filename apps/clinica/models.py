"""Modelos clínicos: catálogo, planes, ítems, evoluciones, odontograma y archivos.

Nada clínico se borra. Evoluciones, registros del odontograma, ítems y
archivos heredan de `Anulable`: se anulan con motivo, usuario y fecha.
"""

from datetime import datetime, time, timedelta
from decimal import Decimal

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
from django.db import models, transaction
from django.db.models import Q
from django.utils import timezone

from apps.controles import intervalos
from apps.controles.intervalos import Unidad
from apps.cuentas.mixins import Anulable, AnulableQuerySet, Auditado

from . import campos_anexos, campos_ficha, fdi
from apps.cuentas.formato import fecha_hora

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
    """Catálogo de tratamientos con su precio de lista (base de los presupuestos).

    En la interfaz se llaman «tratamientos»; el modelo conserva el nombre original.
    """

    codigo = models.CharField("código", max_length=20, unique=True, blank=True, null=True)
    nombre = models.CharField(max_length=150)
    categoria = models.CharField("categoría", max_length=80, blank=True)
    precio = models.DecimalField(**DINERO)
    por_diente = models.BooleanField(
        default=True, help_text="Desmarca si se cobra por boca completa (p. ej. limpieza)."
    )
    usa_caras = models.BooleanField(
        "se indica en caras", default=False,
        help_text="Marca si al presupuestarla hay que decir en qué caras del diente (p. ej. resinas, sellantes).",
    )
    hallazgo_odontograma = models.CharField(
        "marca en el odontograma", max_length=100, blank=True,
        help_text="Al realizarla en un diente, se marca así en el odontograma (p. ej. «Obturación de resina»). "
                  "Vacío = no marca nada.",
    )
    control_cantidad = models.PositiveSmallIntegerField(
        "control a los", null=True, blank=True,
        help_text="Al realizarlo, el paciente entra en la lista de Controles para llamarlo pasado este tiempo "
                  "(p. ej. limpieza: 6 meses). Vacío = no pide control.",
    )
    control_unidad = models.CharField("unidad", max_length=7, choices=Unidad.choices, default=Unidad.MESES)
    activo = models.BooleanField(default=True)

    class Meta:
        verbose_name = "tratamiento"
        verbose_name_plural = "tratamientos (lista de precios)"
        ordering = ["categoria", "nombre"]

    def __str__(self):
        return self.nombre

    @property
    def control_texto(self):
        return intervalos.texto(self.control_cantidad, self.control_unidad)


# ------------------------------------------------ antecedentes y examen


NEGACIONES = {"no", "ninguna", "ninguno", "niega", "nada", "negativo", "no refiere", "no conocidas",
              "ninguna conocida", "-", "—", "n/a", "na"}


def leer_si_no(datos, clave):
    """(respuesta, detalle) de un campo sí/no.

    Si la clave guarda un texto suelto (antes, p. ej., "Alergias" era texto
    libre), se interpreta: "ninguna", "niega"… es No; otro texto es Sí con ese
    texto como detalle.
    """
    valor = datos.get(clave)
    detalle = (datos.get(f"{clave}_detalle") or "").strip()
    if valor in ("si", "no") or valor in (None, ""):
        return valor or "", detalle
    texto = str(valor).strip()
    if texto.lower().rstrip(".") in NEGACIONES:
        return "no", detalle
    return "si", " ".join(x for x in (texto, detalle) if x)


def _texto_de(campo, datos):
    """Valor legible de un campo de la ficha, o "" si está vacío."""
    valor = datos.get(campo.clave)
    if isinstance(valor, list):
        return ", ".join(str(v) for v in valor)
    if campo.tipo == campos_ficha.SI_NO:
        valor, detalle = leer_si_no(datos, campo.clave)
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
                etiqueta = c.etiqueta_alerta or c.etiqueta
                valor = self.datos.get(c.clave)
                if c.tipo == campos_ficha.SI_NO:
                    valor, detalle = leer_si_no(self.datos, c.clave)
                    if valor == "si":
                        salida.append(f"{etiqueta}: {detalle}" if detalle else etiqueta)
                elif valor not in (None, ""):
                    salida.append(f"{etiqueta}: {valor}")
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
        return f"Antecedentes de {self.paciente} · {fecha_hora(self.creado_en)}"

    def save(self, *args, **kwargs):
        if self.pk:
            raise ValidationError("Los antecedentes no se editan: guarda una versión nueva.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("Los antecedentes no se borran: cada cambio queda como una versión nueva.")

    def resumen(self, largo=90):
        """Una línea con lo principal del anexo, para la lista."""
        claves = campos_anexos.RESUMEN.get(self.tipo, ())
        partes = [str(self.datos[k]) for k in claves if self.datos.get(k)]
        if not partes:
            partes = [t for _, filas in self.secciones_con_valores() for _, t in filas][:2]
        texto = " · ".join(partes)
        return texto if len(texto) <= largo else texto[:largo - 1].rstrip() + "…"

    def versiones(self):
        """Todas las versiones de este anexo (mismo tipo y diente), de la más nueva a la más vieja."""
        return (Anexo.objects.filter(paciente_id=self.paciente_id, tipo=self.tipo, diente=self.diente)
                .select_related("profesional", "anulado_por").order_by("-fecha", "-creado_en", "-id"))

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

    @property
    def descuento_items(self):
        return sum((i.descuento for i in self.items_vigentes()), CERO)

    @property
    def editable(self):
        """Se pueden agregar ítems mientras el plan no esté cerrado ni descartado."""
        return self.estado not in (EstadoPlan.TERMINADO, EstadoPlan.NO_ACEPTADO)

    def fases(self, items=None):
        """[(fase, [items], subtotal), ...] con los ítems vigentes, en orden de fase."""
        items = list(self.items_vigentes().select_related("prestacion") if items is None else items)
        salida = []
        for item in items:
            if not salida or salida[-1][0] != item.fase:
                salida.append((item.fase, [], CERO))
            fase, lista, subtotal = salida[-1]
            lista.append(item)
            salida[-1] = (fase, lista, subtotal + item.total)
        return salida

    def cambiar_estado(self, estado):
        self.estado = estado
        ahora = timezone.now()
        if estado in (EstadoPlan.ACEPTADO, EstadoPlan.EN_CURSO) and not self.aceptado_en:
            self.aceptado_en = ahora
        if estado in (EstadoPlan.TERMINADO, EstadoPlan.NO_ACEPTADO):
            self.cerrado_en = self.cerrado_en or ahora
        else:
            self.cerrado_en = None
        self.save(update_fields=["estado", "aceptado_en", "cerrado_en"])

    def actualizar_por_avance(self):
        """Tras una sesión: el plan pasa a "en curso" o, si no queda nada pendiente, a "terminado"."""
        vigentes = self.items_vigentes()
        if not vigentes.exists():
            return
        pendientes = vigentes.filter(estado=EstadoItem.PENDIENTE).exists()
        realizados = vigentes.filter(estado=EstadoItem.REALIZADO).exists()
        if not pendientes:
            nuevo = EstadoPlan.TERMINADO
        elif realizados:
            nuevo = EstadoPlan.EN_CURSO
        else:
            vuelve = self.estado in (EstadoPlan.EN_CURSO, EstadoPlan.TERMINADO)
            nuevo = EstadoPlan.ACEPTADO if vuelve else self.estado
        if nuevo != self.estado:
            self.cambiar_estado(nuevo)


class EstadoItem(models.TextChoices):
    PENDIENTE = "pendiente", "Pendiente"
    REALIZADO = "realizado", "Realizado"


class ItemPlan(Anulable):
    """Un tratamiento dentro de un plan: por diente, caras o boca completa.

    `monto_materiales` es la suma de los materiales de casa dental vigentes del
    ítem (se mantiene al registrar o anular uno) y se cobra al paciente junto
    con el tratamiento.
    """

    plan = models.ForeignKey(PlanTratamiento, on_delete=models.PROTECT, related_name="items")
    prestacion = models.ForeignKey(Prestacion, verbose_name="tratamiento", on_delete=models.PROTECT, related_name="items")
    fase = models.PositiveSmallIntegerField(default=1, help_text="Sección o fase del plan (1, 2, 3…).")
    diente = models.PositiveSmallIntegerField(
        null=True, blank=True, validators=[validar_diente], help_text="FDI. Vacío = boca completa."
    )
    caras = models.CharField(max_length=6, blank=True, validators=[validar_caras], help_text="Letras M, O, D, V, L, C.")
    cantidad = models.PositiveSmallIntegerField(default=1)
    precio_unitario = models.DecimalField(blank=True, help_text="Vacío = precio de lista.", **DINERO)
    descuento = models.DecimalField(default=CERO, **DINERO)
    monto_materiales = models.DecimalField(
        "materiales de casa dental", default=CERO, editable=False, **DINERO
    )
    estado = models.CharField(max_length=10, choices=EstadoItem.choices, default=EstadoItem.PENDIENTE)
    evolucion = models.ForeignKey(
        "Evolucion", on_delete=models.PROTECT, related_name="items_realizados", null=True, blank=True,
        help_text="Sesión en la que se realizó.",
    )
    orden = models.PositiveSmallIntegerField(default=0)
    control_cantidad = models.PositiveSmallIntegerField(
        "control a los", null=True, blank=True,
        help_text="Al realizarlo, el paciente entra en Controles pasado este tiempo. 0 = sin control; "
                  "vacío (ítems anteriores) = lo que diga la lista de precios.",
    )
    control_unidad = models.CharField("unidad", max_length=7, choices=Unidad.choices, default=Unidad.MESES)

    class Meta:
        verbose_name = "ítem del plan"
        verbose_name_plural = "ítems del plan"
        ordering = ["fase", "orden", "id"]

    def __str__(self):
        donde = f" {self.diente}{self.caras}" if self.diente else ""
        return f"{self.prestacion}{donde}"

    @property
    def control(self):
        """(cantidad, unidad) del control al realizarlo, o None si este tratamiento no pide control.

        Lo fija el ítem al agregarlo al plan; los ítems anteriores a eso usan la lista de precios.
        """
        if self.control_cantidad is not None:
            cantidad, unidad = self.control_cantidad, self.control_unidad
        else:
            cantidad, unidad = self.prestacion.control_cantidad, self.prestacion.control_unidad
        return (cantidad, unidad) if cantidad else None

    @property
    def control_texto(self):
        return intervalos.texto(*self.control) if self.control else ""

    @property
    def total_tratamiento(self):
        return max(self.precio_unitario * self.cantidad - self.descuento, CERO)

    @property
    def total(self):
        """Lo que se le cobra al paciente: el tratamiento más sus materiales de casa dental."""
        return self.total_tratamiento + self.monto_materiales

    def actualizar_materiales(self):
        self.monto_materiales = self.materiales.vigentes().aggregate(s=models.Sum("monto"))["s"] or CERO
        self.save(update_fields=["monto_materiales"])

    @property
    def bruto(self):
        return (self.precio_unitario or CERO) * self.cantidad

    def clean(self):
        if self.caras:
            self.caras = fdi.normalizar_caras(self.caras)
            if not self.diente:
                raise ValidationError({"caras": "Indica el diente para marcar caras."})
        if self.precio_unitario is None and self.prestacion_id:
            self.precio_unitario = self.prestacion.precio
        if self.descuento and self.descuento > self.bruto:
            raise ValidationError({"descuento": "El descuento no puede ser mayor que el precio."})

    def save(self, *args, **kwargs):
        if self.precio_unitario is None and self.prestacion_id:
            self.precio_unitario = self.prestacion.precio
        super().save(*args, **kwargs)

    def anular(self, usuario, motivo):
        if self.estado == EstadoItem.REALIZADO and self.evolucion_id:
            raise ValidationError(
                "Este ítem ya se realizó. Para deshacerlo, anula la evolución de la sesión en que se marcó."
            )
        super().anular(usuario, motivo)

    def marcar_realizado(self, evolucion, usuario):
        """Lo marca hecho en `evolucion` y, si el tratamiento lo indica, actualiza el diente."""
        self.estado = EstadoItem.REALIZADO
        self.evolucion = evolucion
        self.save(update_fields=["estado", "evolucion"])
        if self.diente and self.prestacion.hallazgo_odontograma:
            RegistroOdontograma.objects.create(
                paciente=self.plan.paciente, diente=self.diente, caras=self.caras,
                tipo=TipoRegistro.REALIZADO, hallazgo=self.prestacion.hallazgo_odontograma,
                evolucion=evolucion, item_plan=self, creado_por=usuario,
            )


class MaterialCasaDental(Anulable):
    """Material especial comprado en una casa dental para un tratamiento del plan.

    Se le cobra al paciente (suma al total del ítem) y en la liquidación se
    descuenta de lo cobrado por el odontólogo antes de repartir con la clínica,
    con el porcentaje que tenía el odontólogo al registrarlo.
    """

    item = models.ForeignKey(ItemPlan, on_delete=models.PROTECT, related_name="materiales")
    descripcion = models.CharField("material", max_length=200)
    casa_dental = models.CharField("casa dental", max_length=120)
    monto = models.DecimalField(
        "monto (USD)", max_digits=12, decimal_places=2, validators=[MinValueValidator(Decimal("0.01"))]
    )
    fecha = models.DateField("fecha de compra", default=timezone.localdate)
    odontologo = models.ForeignKey(
        settings.AUTH_USER_MODEL, verbose_name="odontólogo", on_delete=models.PROTECT,
        related_name="materiales_casa_dental",
        help_text="A quién se le descuenta en la liquidación (quien hace el tratamiento).",
    )
    porcentaje_clinica = models.DecimalField(
        "porcentaje para la clínica", max_digits=5, decimal_places=2, null=True, blank=True, editable=False,
    )

    class Meta:
        verbose_name = "material de casa dental"
        verbose_name_plural = "materiales de casa dental"
        ordering = ["fecha", "id"]

    def __str__(self):
        return f"{self.descripcion} ({self.casa_dental}) · {self.monto}"

    @transaction.atomic
    def save(self, *args, **kwargs):
        if self._state.adding and self.porcentaje_clinica is None and self.odontologo_id:
            self.porcentaje_clinica = self.odontologo.porcentaje_clinica
        super().save(*args, **kwargs)
        self.item.actualizar_materiales()

    @transaction.atomic
    def anular(self, usuario, motivo):
        super().anular(usuario, motivo)
        self.item.actualizar_materiales()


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
    anexos_revisados = models.ManyToManyField(
        "Anexo", blank=True, related_name="revisado_en",
        help_text="Anexos de la ficha que el odontólogo corroboró que están al día en esta sesión.",
    )

    class Meta:
        verbose_name = "evolución"
        verbose_name_plural = "evoluciones"
        ordering = ["-fecha"]

    def __str__(self):
        return f"{self.paciente} · {self.fecha:%d/%m/%Y}"

    @transaction.atomic
    def marcar_items(self, items, usuario):
        """Marca como realizados los ítems del plan hechos en esta sesión."""
        planes = set()
        for item in items:
            item.marcar_realizado(self, usuario)
            planes.add(item.plan)
        if len(planes) == 1 and not self.plan_id:
            self.plan = next(iter(planes))
            self.save(update_fields=["plan"])
        for plan in planes:
            plan.actualizar_por_avance()

    @transaction.atomic
    def anular(self, usuario, motivo):
        """Al anular la sesión, sus ítems vuelven a pendientes y sus marcas del odontograma se anulan."""
        super().anular(usuario, motivo)
        planes = set()
        for item in self.items_realizados.select_related("plan"):
            item.estado = EstadoItem.PENDIENTE
            item.evolucion = None
            item.save(update_fields=["estado", "evolucion"])
            planes.add(item.plan)
        for registro in self.registros_odontograma.vigentes():
            registro.anular(usuario, f"Se anuló la evolución de la sesión: {motivo}")
        for plan in planes:
            plan.actualizar_por_avance()


# ---------------------------------------------------------------- anexos


class Anexo(FichaConDatos, Anulable):
    """Anexo de especialidad de la ficha: endodoncia, periodontograma, ortodoncia, cirugía o rehabilitación.

    Se llena desde la ficha (pestaña Anexos), no desde la evolución. Los
    campos se definen en `campos_anexos.py` y se guardan en `datos` (JSON).
    La tabla de conductos va en `datos["conductos"]` y el periodontograma en
    `datos["periodontograma"]`. No se edita: para actualizarlo se crea una
    versión nueva (que parte de la anterior) y la vieja queda en el historial.
    En cada evolución el odontólogo corrobora que los anexos vigentes siguen
    al día (`Evolucion.anexos_revisados`).
    """

    paciente = models.ForeignKey("pacientes.Paciente", on_delete=models.PROTECT, related_name="anexos")
    fecha = models.DateField(default=timezone.localdate)
    profesional = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="anexos")
    tipo = models.CharField(max_length=24, help_text="Clave de `campos_anexos.TIPOS` (sin choices: se agregan tipos sin migrar).")
    diente = models.PositiveSmallIntegerField(null=True, blank=True, validators=[validar_diente])

    class Meta:
        verbose_name = "anexo clínico"
        verbose_name_plural = "anexos clínicos"
        ordering = ["-fecha", "-creado_en", "-id"]
        indexes = [models.Index(fields=["paciente", "tipo"])]

    def __str__(self):
        return self.titulo

    @property
    def config(self):
        return campos_anexos.tipo(self.tipo)

    @property
    def SECCIONES(self):  # noqa: N802 (mismo nombre que usa FichaConDatos)
        return self.config.secciones

    @property
    def especialidad(self):
        return self.config.especialidad

    @property
    def titulo(self):
        return f"{self.config.nombre} · {self.diente}" if self.diente else self.config.nombre

    @property
    def conductos(self):
        return self.datos.get("conductos") or []

    @property
    def periodontograma(self):
        return self.datos.get("periodontograma") or {}

    def resumen(self, largo=90):
        """Una línea con lo principal del anexo, para la lista."""
        claves = campos_anexos.RESUMEN.get(self.tipo, ())
        partes = [str(self.datos[k]) for k in claves if self.datos.get(k)]
        if not partes:
            partes = [t for _, filas in self.secciones_con_valores() for _, t in filas][:2]
        texto = " · ".join(partes)
        return texto if len(texto) <= largo else texto[:largo - 1].rstrip() + "…"

    def versiones(self):
        """Todas las versiones de este anexo (mismo tipo y diente), de la más nueva a la más vieja."""
        return (Anexo.objects.filter(paciente_id=self.paciente_id, tipo=self.tipo, diente=self.diente)
                .select_related("profesional", "anulado_por").order_by("-fecha", "-creado_en", "-id"))

    @classmethod
    def vigentes_de(cls, paciente):
        """La versión más reciente de cada anexo del paciente (por tipo y, si aplica, por diente)."""
        vistos, salida = set(), []
        for a in paciente.anexos.vigentes().select_related("profesional").order_by("-fecha", "-creado_en", "-id"):
            clave = (a.tipo, a.diente)
            if clave not in vistos:
                vistos.add(clave)
                salida.append(a)
        orden = [t.clave for t in campos_anexos.TIPOS]
        return sorted(salida, key=lambda a: (orden.index(a.tipo) if a.tipo in orden else 99, a.diente or 0))

    @property
    def reemplazado(self):
        """True si hay una versión más nueva del mismo anexo (mismo tipo y diente)."""
        return (Anexo.objects.vigentes().filter(paciente_id=self.paciente_id, tipo=self.tipo, diente=self.diente)
                .filter(Q(fecha__gt=self.fecha) | Q(fecha=self.fecha, creado_en__gt=self.creado_en)).exists())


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


class SimboloHallazgo(models.TextChoices):
    CARAS = "caras", "Pinta las caras marcadas (o el diente entero)"
    X = "x", "Una X sobre el diente"
    CIRCULO = "circulo", "Contorno alrededor de la corona (corona)"
    TEXTO = "texto", "Solo la abreviatura"
    CONDUCTO = "conducto", "Conductos dentro de la raíz (endodoncia)"
    IMPLANTE = "implante", "Tornillo de implante en lugar de la raíz"
    AUSENTE = "ausente", "Diente tenue con una X (ausente)"


class ColorHallazgo(models.TextChoices):
    # Colores habituales en odontogramas impresos y en software dental.
    SEGUN_TIPO = "", "Según el tipo de registro (rojo por tratar, azul realizado aquí, verde previo)"
    ROJO = "#d92d20", "Rojo: patología, lo que hay que tratar"
    AZUL = "#1f5fbf", "Azul: tratamiento realizado o existente"
    VERDE = "#1a7f37", "Verde: sano, sellante o en buen estado"
    NEGRO = "#1f2937", "Negro: ausente o extraído"
    NARANJA = "#d97706", "Naranja: provisional o a vigilar"
    MORADO = "#7c3aed", "Morado: prótesis u ortodoncia"
    AZUL_BORDE_ROJO = "azul-rojo", "Azul con borde rojo: restauración en mal estado"


class HallazgoOdontograma(Auditado):
    """Lista de hallazgos que se pueden marcar en el odontograma.

    Los registros guardan el nombre del hallazgo como texto, así que un
    hallazgo ya usado no se renombra ni se borra: se desactiva y se crea otro.
    Los desactivados dejan de ofrecerse, pero se siguen dibujando igual en los
    registros que ya los tienen.
    """

    nombre = models.CharField(max_length=100, unique=True)
    simbolo = models.CharField("cómo se dibuja", max_length=10, choices=SimboloHallazgo.choices,
                               default=SimboloHallazgo.CARAS)
    color = models.CharField(max_length=12, choices=ColorHallazgo.choices, blank=True, default="",
                             help_text="Si eliges uno, el hallazgo se dibuja siempre de ese color.")
    abrev = models.CharField("abreviatura", max_length=4, blank=True,
                             help_text="Hasta 4 letras, se escribe junto al diente (p. ej. TC, Imp).")
    activo = models.BooleanField(default=True, help_text="Desmarca para dejar de ofrecerlo.")
    orden = models.PositiveSmallIntegerField(default=100)

    class Meta:
        verbose_name = "hallazgo del odontograma"
        verbose_name_plural = "hallazgos del odontograma"
        ordering = ["orden", "nombre"]

    def __str__(self):
        return self.nombre

    def delete(self, *args, **kwargs):
        raise ValidationError("Los hallazgos no se borran: se desactivan.")

    @property
    def nombre_color(self):
        return self.get_color_display().split(":")[0] if self.color else "Según el tipo"

    def en_uso(self):
        return (RegistroOdontograma.objects.filter(hallazgo=self.nombre).exists()
                or Prestacion.objects.filter(hallazgo_odontograma=self.nombre).exists())

    @classmethod
    def opciones(cls):
        return [(h.nombre, h.nombre) for h in cls.objects.filter(activo=True)]

    @classmethod
    def mapa(cls):
        """{nombre: hallazgo} de todos, activos o no, para dibujar."""
        return {h.nombre: h for h in cls.objects.all()}


class RegistroOdontograma(Anulable):
    """Una marca en un diente (y opcionalmente en sus caras).

    El odontograma de un paciente es la suma de sus registros vigentes. Nunca
    se edita ni borra un registro: se anula y se crea otro. Las versiones
    salen de las fechas de alta y anulación (ver `version_al`).
    """

    paciente = models.ForeignKey("pacientes.Paciente", on_delete=models.PROTECT, related_name="odontograma")
    diente = models.PositiveSmallIntegerField(validators=[validar_diente])
    caras = models.CharField(max_length=6, blank=True, validators=[validar_caras], help_text="Vacío = diente completo.")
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
