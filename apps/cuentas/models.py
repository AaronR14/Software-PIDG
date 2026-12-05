from django.contrib.auth.models import AbstractUser
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from .formato import fecha_hora


class Rol(models.TextChoices):
    ODONTOLOGO = "odontologo", "Odontólogo"
    RECEPCION = "recepcion", "Recepción"


class Usuario(AbstractUser):
    """Usuario del sistema. El rol decide qué partes puede ver.

    - Odontólogo: todo (ficha clínica, odontograma, planes, evoluciones, caja).
    - Recepción: agenda, datos básicos de pacientes y pagos. No ve
      antecedentes médicos ni nada clínico.
    """

    rol = models.CharField(max_length=20, choices=Rol.choices, default=Rol.RECEPCION)
    porcentaje_clinica = models.DecimalField(
        "porcentaje para la clínica", max_digits=5, decimal_places=2, default=0,
        validators=[MinValueValidator(0), MaxValueValidator(100)],
        help_text="Parte de lo que cobra este odontólogo que queda para la clínica (0 a 100).",
    )

    # Datos profesionales que salen en los récipes e indicaciones.
    prefijo = models.CharField("tratamiento", max_length=20, default="Od.", blank=True,
                               help_text="Va antes del nombre en el récipe: Od., Dr., Dra., Esp.")
    especialidad = models.CharField(max_length=120, blank=True, help_text="Ej.: Endodoncista, Ortodoncista.")
    cedula_identidad = models.CharField("cédula de identidad", max_length=20, blank=True)
    cov = models.CharField("N.º COV", max_length=20, blank=True,
                           help_text="Inscripción en el Colegio de Odontólogos de Venezuela.")
    mpps = models.CharField("N.º MPPS (antes MSDS)", max_length=20, blank=True,
                            help_text="Registro en el Ministerio del Poder Popular para la Salud.")
    firma_recipe = models.BinaryField("firma para récipes (PNG)", null=True, blank=True, editable=False)

    # Copia de sus citas en el calendario de su teléfono (ver apps/agenda/calendario_odontologo.py).
    correo_calendario = models.EmailField(
        "correo de su calendario", blank=True,
        help_text="El Gmail (o iCloud) del calendario que usa en su teléfono. Vacío: no se le envían las citas.")
    calendario_activo = models.BooleanField("enviarle sus citas al calendario", default=True)

    class Meta:
        verbose_name = "usuario"
        verbose_name_plural = "usuarios"

    @property
    def es_odontologo(self):
        return self.rol == Rol.ODONTOLOGO

    @property
    def es_recepcion(self):
        return self.rol == Rol.RECEPCION

    def __str__(self):
        return self.get_full_name() or self.username

    @property
    def nombre_profesional(self):
        return " ".join(x for x in (self.prefijo.strip(), str(self)) if x)

    @property
    def registros_profesionales(self):
        """'C.I. V-123 · COV 4567 · MPPS 8910' con lo que esté cargado."""
        partes = [(f"C.I. {self.cedula_identidad}" if self.cedula_identidad else ""),
                  (f"COV {self.cov}" if self.cov else ""), (f"MPPS {self.mpps}" if self.mpps else "")]
        return " · ".join(p for p in partes if p)

    @property
    def destino_calendario(self):
        """Correo al que se le mandan sus citas, o "" si no se le mandan."""
        return self.correo_calendario.strip().lower() if self.calendario_activo and self.es_odontologo else ""

    @property
    def faltan_datos_recipe(self):
        return [n for n, v in (("COV", self.cov), ("MPPS", self.mpps), ("firma", self.firma_recipe)) if not v]


class RegistroAcceso(models.Model):
    """Quién abrió qué ficha clínica y cuándo. Solo se agrega, nunca se edita."""

    usuario = models.ForeignKey(Usuario, on_delete=models.PROTECT, related_name="accesos")
    paciente = models.ForeignKey("pacientes.Paciente", on_delete=models.PROTECT, related_name="accesos")
    vista = models.CharField(max_length=60)
    fecha = models.DateTimeField(auto_now_add=True, db_index=True)
    ip = models.GenericIPAddressField(null=True, blank=True)

    class Meta:
        verbose_name = "registro de acceso"
        verbose_name_plural = "registros de acceso"
        ordering = ["-fecha"]

    def __str__(self):
        return f"{self.usuario} · {self.paciente} · {fecha_hora(self.fecha)}"


def registrar_acceso(request, paciente, vista):
    RegistroAcceso.objects.create(
        usuario=request.user, paciente=paciente, vista=vista, ip=request.META.get("REMOTE_ADDR") or None
    )
