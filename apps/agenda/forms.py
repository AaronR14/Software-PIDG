from datetime import datetime, timedelta

from django import forms
from django.utils import timezone

from apps.cuentas.models import Rol, Usuario
from apps.pacientes.models import Paciente
from apps.pacientes.widgets import BuscadorPaciente

from . import correo
from .models import Cita, EstadoCita
from apps.cuentas.formato import fecha_hora, hora12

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
        fields = ["paciente", "profesional", "motivo", "estado", "notas", "enviar_correo"]
        labels = {"profesional": "Odontólogo", "enviar_correo": "Enviar la cita por correo al paciente"}
        widgets = {"notas": forms.Textarea(attrs={"rows": 2}), "paciente": BuscadorPaciente}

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
        self._preparar_correo()
        self.order_fields(["paciente", "profesional", "fecha", "hora", "duracion", "motivo", "estado", "notas",
                           "enviar_correo", "forzar"])
        self.choques = []

    def _preparar_correo(self, paciente=None):
        """Casilla del correo al paciente: solo aparece si el correo del consultorio está configurado."""
        if not correo.configurado():
            self.fields.pop("enviar_correo", None)
            return
        campo = self.fields.get("enviar_correo")
        if not campo:
            return
        paciente = paciente or (self.instance.paciente if self.instance.paciente_id else None)
        if paciente is None and isinstance(self.initial.get("paciente"), Paciente):
            paciente = self.initial["paciente"]
        texto = "Le llega con botones para guardarla en su calendario. También se avisa si cambia la hora o se cancela."
        if paciente and paciente.email:
            texto = f"Se envía a {paciente.email}. {texto}"
        elif paciente:
            texto = f"{paciente.nombres} no tiene correo registrado en su ficha: agrégalo para poder enviarle la cita."
        if self.instance.pk:
            if self.instance.correo_error:
                texto += f" El último envío falló: {self.instance.correo_error}"
            elif self.instance.correo_enviado_en:
                texto += f" Último correo enviado el {fecha_hora(self.instance.correo_enviado_en)}."
        else:
            self.initial.setdefault("enviar_correo", not paciente or bool(paciente.email))
        campo.help_text = texto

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
                    f"{c.paciente.nombre_completo} ({hora12(c.inicio)})" for c in self.choques
                )
                quien = datos.get("profesional")
                raise forms.ValidationError(
                    f"{quien} ya tiene ese horario ocupado con: {nombres}. Elige otra hora o marca «Agendar aunque se cruce»."
                )
        return datos


def resumen_pendientes(items, max_items=4):
    """Motivo sugerido para la próxima cita: lo que sigue del plan (primera fase con pendientes)."""
    items = list(items)
    if not items:
        return "", None
    primero = items[0]
    siguientes = [i for i in items if i.plan_id == primero.plan_id and i.fase == primero.fase][:max_items]
    partes = [f"{i.prestacion.nombre}{f' {i.diente}{i.caras}' if i.diente else ''}" for i in siguientes]
    return ", ".join(partes)[:200], primero.plan


class ProximaCitaForm(CitaForm):
    """La próxima cita del paciente, desde la pantalla de evolución.

    Usa las mismas reglas que la agenda (choques por odontólogo). El paciente
    ya está elegido: es el de la ficha.
    """

    agendar = forms.BooleanField(label="Agendar la próxima cita", required=False)
    # Los campos van ocultos hasta marcar «Agendar»: el navegador no debe exigirlos.
    use_required_attribute = False

    def __init__(self, *args, paciente, **kwargs):
        kwargs.setdefault("prefix", "proxima")
        super().__init__(*args, **kwargs)
        self.instance.paciente = paciente
        self.fields.pop("paciente")
        self.fields.pop("notas")
        self.initial.pop("enviar_correo", None)  # ahora sí se sabe si el paciente tiene correo
        self._preparar_correo(paciente)
        self.fields["motivo"].widget.attrs.setdefault("placeholder", "Qué se hará en esa cita")
        self.fields["motivo"].help_text = "Sugerido con lo que sigue del plan. Puedes cambiarlo."
        self.order_fields(["agendar", "profesional", "fecha", "hora", "duracion", "motivo", "enviar_correo", "forzar"])
