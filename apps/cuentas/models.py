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
