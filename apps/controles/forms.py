from django import forms
from django.utils import timezone

from apps.agenda.forms import odontologos
from apps.pacientes.models import Paciente
from apps.pacientes.widgets import BuscadorPaciente

from .intervalos import Unidad, sumar
from .models import Control, ContactoControl, ResultadoContacto



def campos_intervalo(ayuda="Llena la fecha a partir de hoy. También puedes escribir la fecha directamente."):
    """«En [cantidad] [días/semanas/meses/años]»: calcula la fecha del control."""
    return (
        forms.IntegerField(label="Dentro de", required=False, min_value=1, max_value=365, help_text=ayuda,
                           widget=forms.NumberInput(attrs={"data-cantidad": "", "placeholder": "Cantidad"})),
        forms.ChoiceField(label="Unidad", required=False, choices=Unidad.choices, initial=Unidad.MESES,
                          widget=forms.Select(attrs={"data-unidad": ""})),
    )


class FechaInput(forms.DateInput):
    def __init__(self, **kwargs):
        super().__init__(attrs={"type": "date"}, format="%Y-%m-%d", **kwargs)


class ControlForm(forms.ModelForm):
    """Control nuevo o editado a mano (lista de controles o ficha del paciente)."""

    class Meta:
        model = Control
        fields = ["paciente", "motivo", "fecha", "profesional", "notas"]
        widgets = {"paciente": BuscadorPaciente, "fecha": FechaInput(), "motivo": forms.TextInput(attrs={"placeholder": "Limpieza, control de ortodoncia…"})}
        help_texts = {"fecha": "Desde esta fecha aparece en la lista para llamarlo."}

    def __init__(self, *args, paciente=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["control_cantidad"], self.fields["control_unidad"] = campos_intervalo()
        self.fields["fecha"].required = False
        self.order_fields(["paciente", "motivo", "control_cantidad", "control_unidad", "fecha", "profesional", "notas"])
        if paciente or self.instance.paciente_id:
            self.fields.pop("paciente")
            if paciente:
                self.instance.paciente = paciente
        else:
            self.fields["paciente"].queryset = Paciente.objects.filter(activo=True).order_by("apellidos", "nombres")
        profesionales = odontologos()
        if self.instance.profesional_id:
            profesionales = profesionales | profesionales.model.objects.filter(pk=self.instance.profesional_id)
        self.fields["profesional"].queryset = profesionales
        self.fields["profesional"].required = False
        self.fields["profesional"].empty_label = "Cualquiera"

    def clean(self):
        datos = super().clean()
        if not datos.get("fecha"):
            if datos.get("control_cantidad"):
                datos["fecha"] = sumar(timezone.localdate(), datos["control_cantidad"],
                                       datos.get("control_unidad") or Unidad.MESES)
                self.instance.fecha = datos["fecha"]
            elif not self.has_error("fecha"):
                self.add_error("fecha", "Indica cuándo le toca: dentro de cuánto tiempo o la fecha.")
        return datos


class ContactoForm(forms.ModelForm):
    """Registrar una llamada o mensaje al paciente."""

    proximo_contacto = forms.DateField(label="Volver a llamar el", required=False, widget=FechaInput(),
                                       help_text="Opcional. Hasta esa fecha no aparece entre los que toca llamar.")

    class Meta:
        model = ContactoControl
        fields = ["medio", "resultado", "nota", "proximo_contacto"]
        widgets = {"nota": forms.TextInput(attrs={"placeholder": "Opcional"})}

    def clean(self):
        datos = super().clean()
        if datos.get("resultado") == ResultadoContacto.MAS_ADELANTE and not datos.get("proximo_contacto"):
            self.add_error("proximo_contacto", "Indica cuándo volver a llamarlo.")
        return datos


class ControlEnEvolucionForm(forms.Form):
    """Bloque «Control» de la evolución: el odontólogo fija cuándo citarlo de nuevo."""

    prefix = "control"
    use_required_attribute = False

    control_cantidad, control_unidad = campos_intervalo(
        "Se calcula desde hoy. También puedes escribir la fecha directamente.")
    fecha = forms.DateField(label="Le toca el", required=False, widget=FechaInput())
    motivo = forms.CharField(label="Para qué", max_length=150, required=False,
                             widget=forms.TextInput(attrs={"placeholder": "Control, limpieza, retiro de puntos…"}))
    cumplidos = forms.ModelMultipleChoiceField(
        label="Controles que se hicieron en esta sesión", required=False, queryset=Control.objects.none(),
        widget=forms.CheckboxSelectMultiple,
        help_text="Se quitan de la lista de pacientes por llamar.",
    )

    def __init__(self, *args, paciente, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["cumplidos"].queryset = paciente.controles.filter(estado__in=["pendiente", "agendado"])
        self.fields["cumplidos"].label_from_instance = lambda c: f"{c.motivo} · le tocaba el {c.fecha:%d/%m/%Y}"
        if not self.fields["cumplidos"].queryset.exists():
            del self.fields["cumplidos"]

    def clean(self):
        datos = super().clean()
        if datos.get("control_cantidad") and not datos.get("control_unidad"):
            datos["control_unidad"] = Unidad.MESES
        if (datos.get("fecha") or datos.get("control_cantidad")) and not datos.get("motivo"):
            datos["motivo"] = "Control"
        return datos
