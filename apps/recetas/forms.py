from django import forms

from apps.cuentas.models import Rol, Usuario

from .models import Medicamento, PlantillaIndicaciones, Recipe

FILAS_MEDICAMENTOS = 8


class RecipeForm(forms.ModelForm):
    plantilla = forms.ModelChoiceField(
        PlantillaIndicaciones.objects.filter(activo=True), required=False, label="Indicaciones después de",
        empty_label="Sin plantilla", help_text="Rellena el texto de abajo; puedes cambiarlo antes de guardar.",
    )
    alergias_revisadas = forms.BooleanField(
        required=False, label="Revisé las alergias y los medicamentos que toma el paciente",
    )

    class Meta:
        model = Recipe
        fields = ["profesional", "plantilla", "indicaciones"]
        widgets = {"indicaciones": forms.Textarea(attrs={"rows": 9, "placeholder": "Una indicación por línea. "
                                                                              "Empieza con «-» para viñetas."})}

    def __init__(self, *args, pide_revision=False, **kwargs):
        super().__init__(*args, **kwargs)
        self.pide_revision = pide_revision
        self.fields["profesional"].queryset = Usuario.objects.filter(rol=Rol.ODONTOLOGO, is_active=True)
        self.fields["indicaciones"].label = "Indicaciones para el paciente"

    def clean(self):
        datos = super().clean()
        if self.pide_revision and not datos.get("alergias_revisadas"):
            self.add_error("alergias_revisadas", "El paciente tiene alergias o falta el dato: confirma que lo revisaste.")
        return datos


class ItemForm(forms.Form):
    medicamento = forms.CharField(max_length=150, required=False, label="Medicamento y concentración",
                                  widget=forms.TextInput(attrs={"list": "lista-medicamentos", "autocomplete": "off",
                                                                "placeholder": "Escribe para buscar…"}))
    presentacion = forms.CharField(max_length=80, required=False, label="Presentación")
    cantidad = forms.IntegerField(min_value=1, max_value=999, required=False, label="Cantidad")
    indicacion = forms.CharField(max_length=250, required=False, label="Cómo tomarlo")

    def clean(self):
        d = super().clean()
        if d.get("medicamento"):
            if not d.get("cantidad"):
                self.add_error("cantidad", "Indica la cantidad.")
            if not d.get("indicacion"):
                self.add_error("indicacion", "Indica cómo tomarlo.")
        elif any(d.get(c) for c in ("presentacion", "cantidad", "indicacion")):
            self.add_error("medicamento", "Falta el medicamento.")
        return d


ItemFormSet = forms.formset_factory(ItemForm, extra=FILAS_MEDICAMENTOS, max_num=FILAS_MEDICAMENTOS)


class MedicamentoForm(forms.ModelForm):
    class Meta:
        model = Medicamento
        fields = ["nombre", "presentacion", "cantidad", "indicacion", "activo"]


class PlantillaIndicacionesForm(forms.ModelForm):
    class Meta:
        model = PlantillaIndicaciones
        fields = ["nombre", "texto", "activo"]
        widgets = {"texto": forms.Textarea(attrs={"rows": 16})}


class DatosProfesionalesForm(forms.ModelForm):
    class Meta:
        model = Usuario
        fields = ["prefijo", "first_name", "last_name", "especialidad", "cedula_identidad", "cov", "mpps"]
        labels = {"first_name": "Nombres", "last_name": "Apellidos"}
