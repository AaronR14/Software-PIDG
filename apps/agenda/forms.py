from datetime import datetime, timedelta

from django import forms
from django.utils import timezone

from apps.cuentas.models import Rol, Usuario
from apps.pacientes.models import Paciente

from .models import Cita, EstadoCita

DURACIONES = [(m, f"{m} min" if m < 60 else f"{m // 60} h{f' {m % 60} min' if m % 60 else ''}")
              for m in (15, 20, 30, 45, 60, 90, 120, 180)]


def odontologos():
    return Usuario.objects.filter(rol=Rol.ODONTOLOGO, is_active=True).order_by("first_name", "last_name", "username")


def citas_que_chocan(inicio, fin, profesional=None, excluir_pk=None):
    """Citas activas (no canceladas ni perdidas) del mismo odontólogo que se solapan con [inicio, fin).

    Cada odontólogo lleva su propia agenda, así que dos citas a la misma hora
    con odontólogos distintos no chocan. Las citas sin odontólogo asignado solo
    se comparan entre sí.
    """
    qs = Cita.objects.filter(inicio__lt=fin, fin__gt=inicio, profesional=profesional).exclude(
        estado__in=[EstadoCita.CANCELADA, EstadoCita.NO_ASISTIO]
    )
    if excluir_pk:
        qs = qs.exclude(pk=excluir_pk)
    return qs.select_related("paciente")


class CitaForm(forms.ModelForm):
    """Crear o mover una cita: fecha, hora y duración en lugar de inicio y fin."""

    fecha = forms.DateField(widget=forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"))
    hora = forms.TimeField(widget=forms.TimeInput(attrs={"type": "time", "step": 300}, format="%H:%M"))
    duracion = forms.TypedChoiceField(label="Duración", choices=DURACIONES, coerce=int, initial=30)
    forzar = forms.BooleanField(
        label="Agendar aunque se cruce con otra cita", required=False, widget=forms.HiddenInput
    )

    class Meta:
        model = Cita
        fields = ["paciente", "profesional", "motivo", "estado", "notas"]
        labels = {"profesional": "Odontólogo"}
        widgets = {"notas": forms.Textarea(attrs={"rows": 2})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        activos = Paciente.objects.filter(activo=True)
        if self.instance.pk:
            activos = activos | Paciente.objects.filter(pk=self.instance.paciente_id)
            inicio = timezone.localtime(self.instance.inicio)
            self.initial.setdefault("fecha", inicio.date())
            self.initial.setdefault("hora", inicio.time())
            minutos = int((self.instance.fin - self.instance.inicio).total_seconds() // 60)
            if minutos not in dict(DURACIONES):
                self.fields["duracion"].choices = sorted(DURACIONES + [(minutos, f"{minutos} min")])
            self.initial.setdefault("duracion", minutos)
        else:
            self.fields.pop("estado")
        self.fields["paciente"].queryset = activos.order_by("apellidos", "nombres")
        profesionales = odontologos()
        if self.instance.profesional_id:
            profesionales = profesionales | Usuario.objects.filter(pk=self.instance.profesional_id)
        self.fields["profesional"].queryset = profesionales
        self.fields["profesional"].required = True
        self.order_fields(["paciente", "profesional", "fecha", "hora", "duracion", "motivo", "estado", "notas", "forzar"])
        self.choques = []

    def clean(self):
        datos = super().clean()
        fecha, hora, duracion = datos.get("fecha"), datos.get("hora"), datos.get("duracion")
        if fecha and hora and duracion:
            inicio = timezone.make_aware(datetime.combine(fecha, hora))
            fin = inicio + timedelta(minutes=duracion)
            self.instance.inicio, self.instance.fin = inicio, fin
            estado = datos.get("estado", self.instance.estado)
            if estado not in (EstadoCita.CANCELADA, EstadoCita.NO_ASISTIO):
                self.choques = list(citas_que_chocan(inicio, fin, datos.get("profesional"), self.instance.pk))
            if self.choques and not datos.get("forzar"):
                self.fields["forzar"].widget = forms.CheckboxInput()
                nombres = ", ".join(
                    f"{c.paciente.nombre_completo} ({timezone.localtime(c.inicio):%H:%M})" for c in self.choques
                )
                quien = datos.get("profesional")
                raise forms.ValidationError(
                    f"{quien} ya tiene ese horario ocupado con: {nombres}. Elige otra hora o marca «Agendar aunque se cruce»."
                )
        return datos
