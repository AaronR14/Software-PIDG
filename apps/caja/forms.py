from decimal import Decimal

from django import forms

from apps.cuentas.models import Rol, Usuario

from .models import MEDIOS_EN_BS, CierreCaja, Pago, TasaCambio


class PagoForm(forms.ModelForm):
    class Meta:
        model = Pago
        fields = ["medio", "monto", "monto_bs", "tasa", "referencia", "odontologo", "notas"]
        widgets = {
            "notas": forms.Textarea(attrs={"rows": 2}),
            "monto": forms.NumberInput(attrs={"step": "0.01", "min": "0.01", "inputmode": "decimal"}),
            "monto_bs": forms.NumberInput(attrs={"step": "0.01", "min": "0.01", "inputmode": "decimal"}),
            "tasa": forms.NumberInput(attrs={"step": "0.0001", "min": "0.0001", "inputmode": "decimal"}),
        }
        help_texts = {
            "monto": "Lo que entrega el paciente. Lo que pase de los tratamientos elegidos queda como saldo a favor.",
            "monto_bs": "Viene calculado: divisas × tasa. Si entró otro monto en bolívares, escríbelo y se calculan las divisas.",
            "tasa": "Tasa oficial del euro del BCV (bolívares por cada divisa).",
        }

    def __init__(self, *args, paciente, tasa_fija=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.instance.paciente = paciente
        if tasa_fija is not None:
            # La tasa del BCV del día: recepción y odontólogos no la cambian; el administrador sí.
            self.fields["tasa"].disabled = True
            self.fields["tasa"].initial = tasa_fija
            self.initial["tasa"] = tasa_fija
        self.fields["monto"].required = False
        self.fields["odontologo"].queryset = Usuario.objects.filter(rol=Rol.ODONTOLOGO, is_active=True).order_by(
            "first_name", "last_name", "username"
        )
        self.fields["odontologo"].empty_label = "Sin asignar"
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


class TasaForm(forms.ModelForm):
    # Texto y no número: así se acepta la tasa copiada del BCV con coma y puntos de miles.
    euro = forms.CharField(label="Bs por euro (EUR)", widget=forms.TextInput(
        attrs={"inputmode": "decimal", "autocomplete": "off"}),
        help_text="La que se usa para cobrar. Cópiala tal cual del BCV, por ejemplo 1.013,25437333.")
    dolar = forms.CharField(label="Bs por dólar (USD)", required=False, widget=forms.TextInput(
        attrs={"inputmode": "decimal", "autocomplete": "off"}), help_text="Opcional, solo de referencia.")

    class Meta:
        model = TasaCambio
        fields = ["fecha", "euro", "dolar", "nota"]
        widgets = {
            "fecha": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
            "nota": forms.TextInput(attrs={"placeholder": "Por ejemplo: la página del BCV no abría"}),
        }
        labels = {"nota": "Nota"}
        help_texts = {
            "fecha": "La «Fecha Valor» que muestra el BCV.",
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Si ya hay una tasa de esa fecha se corrige en vez de dar «ya existe».
        self.fields["fecha"].validators = []

    def validate_unique(self):
        pass

    def _decimal(self, campo):
        texto = (self.data.get(self.add_prefix(campo)) or "").strip()
        if not texto:
            return None
        from .tasa_bcv import ErrorTasa, _numero
        if "," not in texto:
            texto = texto.replace(".", ",") if texto.count(".") == 1 else texto
        try:
            return _numero(texto).quantize(Decimal("0.00000001"))
        except ErrorTasa:
            raise forms.ValidationError("Escribe un número, por ejemplo 1.013,25.")

    def clean_euro(self):
        valor = self._decimal("euro")
        if valor is None:
            raise forms.ValidationError("Escribe la tasa del euro.")
        return valor

    def clean_dolar(self):
        return self._decimal("dolar")
