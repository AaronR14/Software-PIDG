from pathlib import Path

from django import forms

from .models import Paciente

FORMATOS_FOTO = (".jpg", ".jpeg", ".png", ".webp")
FOTO_MAX_MB = 5


class PacienteForm(forms.ModelForm):
    """Alta y edición. Para recepción se quitan los campos clínicos."""

    class Meta:
        model = Paciente
        fields = [
            "nombres", "apellidos", "cedula", "fecha_nacimiento", "sexo", "telefono", "email",
            "direccion", "contacto_emergencia", "foto", "denticion", "notas", "activo",
        ]
        widgets = {
            "fecha_nacimiento": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
            "telefono": forms.TextInput(attrs={"placeholder": "+58 414 1234567", "inputmode": "tel"}),
            "cedula": forms.TextInput(attrs={"placeholder": "V-12345678"}),
            "notas": forms.Textarea(attrs={"rows": 2}),
            # Se dibuja a mano en pacientes/_campo_foto.html (botón en español y vista previa en círculo).
            "foto": forms.ClearableFileInput,
        }

    def __init__(self, *args, ver_clinico=False, **kwargs):
        super().__init__(*args, **kwargs)
        if not ver_clinico:
            for campo in Paciente.CAMPOS_CLINICOS:
                self.fields.pop(campo, None)
        if self.instance.pk is None:
            self.fields.pop("activo", None)

    def clean_cedula(self):
        cedula = (self.cleaned_data.get("cedula") or "").strip().upper()
        return cedula or None  # vacío -> NULL, para que la unicidad no choque

    def clean_foto(self):
        foto = self.cleaned_data.get("foto")
        if foto and hasattr(foto, "content_type"):  # recién subida (no la que ya tenía)
            if Path(foto.name).suffix.lower() not in FORMATOS_FOTO:
                raise forms.ValidationError("La foto debe ser JPG, PNG o WEBP.")
            if foto.size > FOTO_MAX_MB * 1024 * 1024:
                raise forms.ValidationError(f"La foto pesa más de {FOTO_MAX_MB} MB.")
        return foto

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


class PacienteRapidoForm(PacienteForm):
    """Lo mínimo para agendar a un paciente nuevo; el resto se completa en su ficha."""

    class Meta(PacienteForm.Meta):
        fields = ["nombres", "apellidos", "cedula", "telefono", "email"]

    def clean_cedula(self):
        cedula = super().clean_cedula()
        otro = cedula and Paciente.objects.filter(cedula__iexact=cedula).first()
        if otro:
            self.existente = otro
            raise forms.ValidationError(f"ya está registrada a nombre de {otro.nombre_completo}.")
        return cedula
