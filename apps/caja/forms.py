from decimal import Decimal

from django import forms

from apps.clinica.models import EstadoPlan
from apps.cuentas.models import Rol, Usuario

from .models import MEDIOS_EN_BS, CierreCaja, Pago


class PagoForm(forms.ModelForm):
    class Meta:
        model = Pago
        fields = ["medio", "monto", "monto_bs", "tasa", "referencia", "odontologo", "plan", "notas"]
        widgets = {
            "notas": forms.Textarea(attrs={"rows": 2}),
            "monto": forms.NumberInput(attrs={"step": "0.01", "min": "0.01", "inputmode": "decimal"}),
            "monto_bs": forms.NumberInput(attrs={"step": "0.01", "min": "0.01", "inputmode": "decimal"}),
            "tasa": forms.NumberInput(attrs={"step": "0.0001", "min": "0.0001", "inputmode": "decimal"}),
        }
        help_texts = {
            "monto": "Lo que se abona a la cuenta del paciente.",
            "monto_bs": "Si entró en bolívares. Con la tasa, el sistema calcula los dólares.",
            "tasa": "Tasa del día que usa el consultorio (por ejemplo, la del BCV).",
        }

    def __init__(self, *args, paciente, **kwargs):
        super().__init__(*args, **kwargs)
        self.instance.paciente = paciente
        self.fields["monto"].required = False
        self.fields["odontologo"].queryset = Usuario.objects.filter(rol=Rol.ODONTOLOGO, is_active=True).order_by(
            "first_name", "last_name", "username"
        )
        self.fields["odontologo"].empty_label = "Sin asignar"
        self.fields["plan"].queryset = paciente.planes.exclude(estado=EstadoPlan.NO_ACEPTADO)
        self.fields["plan"].empty_label = "Abono a la cuenta (sin plan)"
        self.fields["plan"].label = "Plan de tratamiento"
        self.fields["plan"].label_from_instance = lambda p: f"{p.nombre} ({p.get_estado_display().lower()})"
        self.medios_en_bs = [m.value for m in MEDIOS_EN_BS]

    def clean(self):
        datos = super().clean()
        medio = datos.get("medio")
        if medio and medio not in self.medios_en_bs and not datos.get("monto"):
            self.add_error("monto", "Indica el monto en dólares.")
        return datos


class CierreForm(forms.ModelForm):
    class Meta:
        model = CierreCaja
        fields = ["efectivo_usd_contado", "efectivo_bs_contado", "notas"]
        widgets = {
            "efectivo_usd_contado": forms.NumberInput(attrs={"step": "0.01", "min": "0"}),
            "efectivo_bs_contado": forms.NumberInput(attrs={"step": "0.01", "min": "0"}),
            "notas": forms.Textarea(attrs={"rows": 2}),
        }

    def clean_efectivo_usd_contado(self):
        return self._no_negativo("efectivo_usd_contado")

    def clean_efectivo_bs_contado(self):
        return self._no_negativo("efectivo_bs_contado")

    def _no_negativo(self, campo):
        v = self.cleaned_data[campo]
        if v < Decimal("0"):
            raise forms.ValidationError("No puede ser negativo.")
        return v
