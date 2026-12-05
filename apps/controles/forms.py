from django import forms

from apps.agenda.forms import odontologos
from apps.pacientes.models import Paciente

from .models import Control, ContactoControl, ResultadoContacto

PLAZOS = [(1, "1 mes"), (3, "3 meses"), (6, "6 meses"), (12, "1 año")]


class FechaInput(forms.DateInput):
    def __init__(self, **kwargs):
        super().__init__(attrs={"type": "date"}, format="%Y-%m-%d", **kwargs)


class ControlForm(forms.ModelForm):
    """Control nuevo o editado a mano (lista de controles o ficha del paciente)."""

    class Meta:
        model = Control
        fields = ["paciente", "motivo", "fecha", "profesional", "notas"]
        widgets = {"fecha": FechaInput(), "motivo": forms.TextInput(attrs={"placeholder": "Limpieza, control de ortodoncia…"})}
        help_texts = {"fecha": "Desde esta fecha aparece en la lista para llamarlo."}

    def __init__(self, *args, paciente=None, **kwargs):
        super().__init__(*args, **kwargs)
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
        self.plazos = PLAZOS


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

    fecha = forms.DateField(label="Citar a control el", required=False, widget=FechaInput())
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
        self.plazos = PLAZOS

    def clean(self):
        datos = super().clean()
        if datos.get("fecha") and not datos.get("motivo"):
            datos["motivo"] = "Control"
        return datos
