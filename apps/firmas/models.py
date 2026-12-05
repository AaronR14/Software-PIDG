"""Consentimientos informados y firmas manuscritas de los pacientes.

La firma se dibuja con el dedo o el lápiz (en la pantalla de la PC si es
táctil, o en el teléfono del odontólogo con un código QR). Se guarda la
imagen junto con la fecha y hora, quién la recogió, desde qué equipo y la
huella (SHA-256) del texto exacto que se firmó. Una firma no se edita ni se
borra: solo se anula con motivo. No es una firma electrónica certificada
(SUSCERTE): es la constancia de que el paciente firmó ese texto.
"""

import hashlib
import secrets
from datetime import timedelta

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone

from apps.cuentas.formato import fecha_hora

from apps.cuentas.mixins import Anulable, Auditado

MINUTOS_SOLICITUD = 10
CAMPOS_ANULACION = {"anulado", "motivo_anulacion", "anulado_por", "anulado_en"}


class TipoDocumento(models.TextChoices):
    CONSENTIMIENTO = "consentimiento", "Consentimiento informado"
    PLAN = "plan", "Plan de tratamiento (presupuesto aceptado)"
    EVOLUCION = "evolucion", "Tratamiento realizado"


class _Seguro(dict):
    """Para las plantillas: un marcador desconocido se deja tal cual en vez de fallar."""

    def __missing__(self, clave):
        return "{" + clave + "}"


class PlantillaConsentimiento(Auditado):
    """Texto base de un consentimiento por tipo de tratamiento. Lo editan los odontólogos.

    Cambiar una plantilla no cambia los consentimientos ya creados: cada uno
    guarda una copia del texto el día que se generó.
    """

    MARCADORES = ("paciente", "cedula", "odontologo", "fecha", "detalle")

    nombre = models.CharField("tratamiento", max_length=120, unique=True,
                              help_text="Ej.: Endodoncia, Exodoncia, Implante, Blanqueamiento.")
    texto = models.TextField(help_text="Puedes usar {paciente}, {cedula}, {odontologo}, {fecha} y {detalle} "
                                       "(diente o zona). Se reemplazan al generar el consentimiento.")
    activo = models.BooleanField(default=True, help_text="Desmarca para dejar de ofrecerla.")
    actualizado_en = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "plantilla de consentimiento"
        verbose_name_plural = "plantillas de consentimiento"
        ordering = ["nombre"]

    def __str__(self):
        return self.nombre

    def rellenar(self, paciente, odontologo, detalle="", fecha=None):
        fecha = fecha or timezone.localdate()
        return self.texto.format_map(_Seguro(
            paciente=paciente.nombre_completo, cedula=paciente.cedula or "sin cédula",
            odontologo=str(odontologo or ""), fecha=fecha.strftime("%d/%m/%Y"), detalle=detalle or "",
        ))


class Consentimiento(Anulable):
    """Consentimiento informado generado desde una plantilla. No se edita: si hay un error, se anula."""

    paciente = models.ForeignKey("pacientes.Paciente", on_delete=models.PROTECT, related_name="consentimientos")
    plantilla = models.ForeignKey(PlantillaConsentimiento, on_delete=models.PROTECT, null=True, blank=True,
                                  related_name="consentimientos")
    titulo = models.CharField("tratamiento", max_length=150)
    detalle = models.CharField("diente o zona", max_length=120, blank=True)
    texto = models.TextField()
    profesional = models.ForeignKey(settings.AUTH_USER_MODEL, verbose_name="odontólogo", on_delete=models.PROTECT,
                                    related_name="consentimientos")
    fecha = models.DateField(default=timezone.localdate)

    class Meta:
        verbose_name = "consentimiento informado"
        verbose_name_plural = "consentimientos informados"
        ordering = ["-fecha", "-id"]

    def __str__(self):
        return f"Consentimiento {self.titulo}" + (f" ({self.detalle})" if self.detalle else "")


class Firma(Anulable):
    """Firma manuscrita del paciente (o su representante) sobre un documento. Inmutable."""

    class Medio(models.TextChoices):
        PANTALLA = "pantalla", "Pantalla de la PC"
        TELEFONO = "telefono", "Teléfono del odontólogo"

    class Calidad(models.TextChoices):
        PACIENTE = "paciente", "Paciente"
        REPRESENTANTE = "representante", "Representante legal"

    paciente = models.ForeignKey("pacientes.Paciente", on_delete=models.PROTECT, related_name="firmas")
    tipo = models.CharField(max_length=16, choices=TipoDocumento.choices)
    consentimiento = models.ForeignKey(Consentimiento, on_delete=models.PROTECT, null=True, blank=True,
                                       related_name="firmas")
    plan = models.ForeignKey("clinica.PlanTratamiento", on_delete=models.PROTECT, null=True, blank=True,
                             related_name="firmas")
    evolucion = models.ForeignKey("clinica.Evolucion", on_delete=models.PROTECT, null=True, blank=True,
                                  related_name="firmas")
    imagen = models.BinaryField("firma (PNG)")
    firmante = models.CharField("nombre de quien firma", max_length=150)
    calidad = models.CharField("firma como", max_length=16, choices=Calidad.choices, default=Calidad.PACIENTE)
    cedula_firmante = models.CharField("cédula de quien firma", max_length=20, blank=True)
    firmado_en = models.DateTimeField("firmado el", default=timezone.now)
    recogida_por = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="firmas_recogidas")
    medio = models.CharField(max_length=10, choices=Medio.choices, default=Medio.PANTALLA)
    ip = models.GenericIPAddressField(null=True, blank=True)
    dispositivo = models.CharField(max_length=250, blank=True)
    documento = models.TextField("texto firmado", help_text="Copia exacta del texto que vio el paciente al firmar.")
    hash_documento = models.CharField("huella del documento (SHA-256)", max_length=64)
    hash_imagen = models.CharField("huella de la firma (SHA-256)", max_length=64)

    class Meta:
        verbose_name = "firma"
        verbose_name_plural = "firmas"
        ordering = ["-firmado_en"]
        constraints = [
            models.CheckConstraint(
                name="firma_un_solo_documento",
                condition=(
                    models.Q(tipo="consentimiento", consentimiento__isnull=False, plan__isnull=True, evolucion__isnull=True)
                    | models.Q(tipo="plan", plan__isnull=False, consentimiento__isnull=True, evolucion__isnull=True)
                    | models.Q(tipo="evolucion", evolucion__isnull=False, consentimiento__isnull=True, plan__isnull=True)
                ),
            ),
        ]

    def __str__(self):
        return f"Firma de {self.firmante} · {self.get_tipo_display()} · {fecha_hora(self.firmado_en)}"

    def save(self, *args, **kwargs):
        if self.pk and not (set(kwargs.get("update_fields") or ()) and set(kwargs["update_fields"]) <= CAMPOS_ANULACION):
            raise ValidationError("Una firma no se modifica. Si hay un error, anúlala y pide una nueva.")
        if not self.pk:
            self.hash_documento = huella(self.documento)
            self.hash_imagen = hashlib.sha256(bytes(self.imagen)).hexdigest()
        super().save(*args, **kwargs)

    @property
    def objeto(self):
        return getattr(self, self.tipo)

    def documento_vigente(self):
        """True si el documento todavía dice exactamente lo que se firmó."""
        from .documentos import texto_de

        return huella(texto_de(self.tipo, self.objeto)) == self.hash_documento


def huella(texto):
    return hashlib.sha256(texto.encode("utf-8")).hexdigest()


def _token():
    return secrets.token_urlsafe(24)


def _expira():
    return timezone.now() + timedelta(minutes=MINUTOS_SOLICITUD)


class SolicitudFirma(models.Model):
    """Enlace de un solo uso (con QR) para firmar desde el teléfono. Caduca en pocos minutos."""

    token = models.CharField(max_length=64, unique=True, default=_token, editable=False)
    paciente = models.ForeignKey("pacientes.Paciente", on_delete=models.PROTECT, related_name="+")
    tipo = models.CharField(max_length=16, choices=TipoDocumento.choices)
    objeto_id = models.PositiveBigIntegerField()
    firmante = models.CharField(max_length=150)
    calidad = models.CharField(max_length=16, choices=Firma.Calidad.choices, default=Firma.Calidad.PACIENTE)
    cedula_firmante = models.CharField(max_length=20, blank=True)
    creada_por = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    creada_en = models.DateTimeField(default=timezone.now)
    expira_en = models.DateTimeField(default=_expira)
    cancelada = models.BooleanField(default=False)
    firma = models.OneToOneField(Firma, on_delete=models.PROTECT, null=True, blank=True, related_name="solicitud")

    class Meta:
        verbose_name = "solicitud de firma por teléfono"
        verbose_name_plural = "solicitudes de firma por teléfono"
        ordering = ["-creada_en"]

    @property
    def estado(self):
        if self.firma_id:
            return "firmada"
        if self.cancelada:
            return "cancelada"
        if timezone.now() >= self.expira_en:
            return "vencida"
        return "pendiente"

    @property
    def abierta(self):
        return self.estado == "pendiente"
