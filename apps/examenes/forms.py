from django import forms

from apps.cuentas.models import Rol, Usuario

from .models import Examen, OrdenExamenes


class OrdenForm(forms.ModelForm):
    examenes_ids = forms.ModelMultipleChoiceField(
        Examen.objects.filter(activo=True), required=False, widget=forms.CheckboxSelectMultiple, label="Exámenes",
    )
    otros = forms.CharField(
        required=False, max_length=300, label="Otros exámenes",
        help_text="Los que no estén en la lista, separados por coma. Se agregan a la lista para la próxima vez.",
    )

    class Meta:
        model = OrdenExamenes
        fields = ["profesional", "motivo", "indicaciones"]
        widgets = {"indicaciones": forms.Textarea(attrs={"rows": 3, "placeholder": "Ej.: ayuno de 8 horas."})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["profesional"].queryset = Usuario.objects.filter(rol=Rol.ODONTOLOGO, is_active=True)

    def otros_nombres(self):
        vistos, salida = set(), []
        for n in (self.cleaned_data.get("otros") or "").split(","):
            n = " ".join(n.split())
            if n and n.lower() not in vistos:
                vistos.add(n.lower())
                salida.append(n[:120])
        return salida

    def clean(self):
        datos = super().clean()
        if not datos.get("examenes_ids") and not self.otros_nombres():
            raise forms.ValidationError("Marca al menos un examen.")
        return datos


class ExamenForm(forms.ModelForm):
    class Meta:
        model = Examen
        fields = ["nombre", "categoria", "preoperatorio", "orden", "activo"]
