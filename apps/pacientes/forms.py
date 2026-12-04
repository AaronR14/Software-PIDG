from django import forms

from .models import Paciente


class PacienteForm(forms.ModelForm):
    """Alta y edición. Para recepción se quitan los campos clínicos."""

    class Meta:
        model = Paciente
        fields = [
            "nombres", "apellidos", "cedula", "fecha_nacimiento", "sexo", "telefono", "email",
            "direccion", "contacto_emergencia", "antecedentes_medicos", "alergias", "medicamentos",
            "denticion", "notas", "activo",
        ]
        widgets = {
            "fecha_nacimiento": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
            "telefono": forms.TextInput(attrs={"placeholder": "+58 414 1234567", "inputmode": "tel"}),
            "cedula": forms.TextInput(attrs={"placeholder": "V-12345678"}),
            "antecedentes_medicos": forms.Textarea(attrs={"rows": 3}),
            "alergias": forms.Textarea(attrs={"rows": 2}),
            "medicamentos": forms.Textarea(attrs={"rows": 2}),
            "notas": forms.Textarea(attrs={"rows": 2}),
        }

    def __init__(self, *args, ver_clinico=False, **kwargs):
        super().__init__(*args, **kwargs)
        if not ver_clinico:
            for campo in Paciente.CAMPOS_CLINICOS:
                self.fields.pop(campo, None)
        if self.instance.pk is None:
            self.fields.pop("activo")

    def clean_cedula(self):
        cedula = (self.cleaned_data.get("cedula") or "").strip().upper()
        return cedula or None  # vacío -> NULL, para que la unicidad no choque

    def clean(self):
        datos = super().clean()
        for campo in ("nombres", "apellidos", "telefono"):
            if isinstance(datos.get(campo), str):
                datos[campo] = " ".join(datos[campo].split())
        return datos

    @property
    def campos_clinicos(self):
        return [self[c] for c in Paciente.CAMPOS_CLINICOS if c in self.fields]

    @property
    def campos_basicos(self):
        return [self[c] for c in self.fields if c not in Paciente.CAMPOS_CLINICOS]
