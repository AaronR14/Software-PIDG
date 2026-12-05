from django import forms

from apps.cuentas.models import Rol, Usuario

from .models import Consentimiento, Firma, PlantillaConsentimiento


class PlantillaForm(forms.ModelForm):
    class Meta:
        model = PlantillaConsentimiento
        fields = ["nombre", "texto", "activo"]
        widgets = {"texto": forms.Textarea(attrs={"rows": 18})}


class ConsentimientoForm(forms.ModelForm):
    plantilla = forms.ModelChoiceField(PlantillaConsentimiento.objects.filter(activo=True), label="Tratamiento",
                                       empty_label="Elige la plantilla…")

    class Meta:
        model = Consentimiento
        fields = ["plantilla", "detalle", "profesional"]
        widgets = {"detalle": forms.TextInput(attrs={"placeholder": "Ej.: diente 36, cuadrante superior derecho"})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["profesional"].queryset = Usuario.objects.filter(rol=Rol.ODONTOLOGO, is_active=True)
        self.fields["detalle"].required = False


class FirmanteForm(forms.Form):
    firmante = forms.CharField(label="Nombre de quien firma", max_length=150)
    calidad = forms.ChoiceField(label="Firma como", choices=Firma.Calidad.choices)
    cedula_firmante = forms.CharField(label="Cédula de quien firma", max_length=20, required=False)

    def clean(self):
        datos = super().clean()
        if datos.get("calidad") == Firma.Calidad.REPRESENTANTE and not datos.get("cedula_firmante"):
            self.add_error("cedula_firmante", "Indica la cédula del representante.")
        return datos


class FirmaForm(FirmanteForm):
    trazo = forms.CharField(widget=forms.HiddenInput, error_messages={"required": "Falta la firma: firma en el recuadro."})
