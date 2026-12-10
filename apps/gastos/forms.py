from django import forms

from apps.caja.models import MEDIOS_EN_BS

from .models import CategoriaGasto, Gasto

DEC = {"step": "0.01", "min": "0.01", "inputmode": "decimal"}

TIPOS_COMPROBANTE = {"image/jpeg", "image/png", "image/webp", "image/heic", "application/pdf"}
MAX_COMPROBANTE = 10 * 1024 * 1024


class GastoForm(forms.ModelForm):
    class Meta:
        model = Gasto
        fields = ["fecha", "categoria", "descripcion", "proveedor", "medio", "monto", "monto_bs", "tasa", "de_caja",
                  "referencia", "comprobante", "notas"]
        widgets = {
            "fecha": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
            "monto": forms.NumberInput(attrs=DEC),
            "monto_bs": forms.NumberInput(attrs=DEC),
            "tasa": forms.NumberInput(attrs={"step": "0.0001", "min": "0.0001", "inputmode": "decimal"}),
            "notas": forms.Textarea(attrs={"rows": 2}),
            "proveedor": forms.TextInput(attrs={"list": "proveedores-gasto", "autocomplete": "off"}),
            "comprobante": forms.ClearableFileInput(attrs={"accept": "image/*,application/pdf"}),
        }
        help_texts = {
            "monto_bs": "Si se pagó en bolívares: escribe lo que salió y se calculan las divisas con la tasa.",
            "tasa": "Tasa EURO del BCV del día (bolívares por cada divisa).",
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        activas = CategoriaGasto.objects.filter(activa=True)
        if self.instance.categoria_id:
            activas = activas | CategoriaGasto.objects.filter(pk=self.instance.categoria_id)
        self.fields["categoria"].queryset = activas.order_by("nombre")
        self.fields["categoria"].empty_label = "Elige…"
        self.medios_en_bs = [m.value for m in MEDIOS_EN_BS]

    def clean_comprobante(self):
        f = self.cleaned_data.get("comprobante")
        if f and hasattr(f, "content_type"):
            if f.content_type not in TIPOS_COMPROBANTE:
                raise forms.ValidationError("Sube una foto (JPG, PNG) o un PDF.")
            if f.size > MAX_COMPROBANTE:
                raise forms.ValidationError("El archivo pasa de 10 MB.")
        return f


class CategoriaForm(forms.ModelForm):
    class Meta:
        model = CategoriaGasto
        fields = ["nombre"]
        widgets = {"nombre": forms.TextInput(attrs={"placeholder": "Nueva categoría"})}
