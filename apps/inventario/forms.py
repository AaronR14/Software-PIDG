from decimal import Decimal

from django import forms

from apps.cuentas.models import Rol, Usuario

from .models import Material

DEC = {"step": "0.01", "min": "0", "inputmode": "decimal"}
FECHA = forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d")


class MaterialForm(forms.ModelForm):
    existencia_inicial = forms.DecimalField(
        label="Cuánto hay ahora", required=False, min_value=Decimal("0"), max_digits=10, decimal_places=2,
        widget=forms.NumberInput(attrs=DEC), help_text="Cuéntalo en el depósito. Queda como existencia inicial.")

    class Meta:
        model = Material
        fields = ["nombre", "categoria", "unidad", "minimo", "proveedor", "costo", "vence", "activo", "notas"]
        widgets = {
            "minimo": forms.NumberInput(attrs=DEC),
            "costo": forms.NumberInput(attrs=DEC),
            "vence": FECHA,
            "notas": forms.Textarea(attrs={"rows": 2}),
            "categoria": forms.TextInput(attrs={"list": "categorias-material", "autocomplete": "off"}),
            "proveedor": forms.TextInput(attrs={"list": "proveedores", "autocomplete": "off"}),
            "unidad": forms.TextInput(attrs={"list": "unidades", "autocomplete": "off"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance.pk:
            del self.fields["existencia_inicial"]
        else:
            del self.fields["activo"]
            self.order_fields(["nombre", "categoria", "unidad", "existencia_inicial", "minimo"])


def _odontologos():
    return Usuario.objects.filter(rol=Rol.ODONTOLOGO, is_active=True).order_by("first_name", "last_name", "username")


class EntradaForm(forms.Form):
    cantidad = forms.DecimalField(min_value=Decimal("0.01"), max_digits=10, decimal_places=2,
                                  widget=forms.NumberInput(attrs={**DEC, "min": "0.01", "autofocus": True}))
    fecha = forms.DateField(widget=FECHA)
    costo = forms.DecimalField(label="Costo por unidad (USD)", required=False, min_value=Decimal("0"),
                               max_digits=12, decimal_places=2, widget=forms.NumberInput(attrs=DEC),
                               help_text="Opcional. Sirve para saber cuánto vale lo que hay en el depósito.")
    vence = forms.DateField(label="Vence", required=False, widget=FECHA, help_text="Opcional: fecha de vencimiento del lote.")
    nota = forms.CharField(required=False, max_length=200,
                           widget=forms.TextInput(attrs={"placeholder": "Por ejemplo: factura 1234"}))
    anotar_gasto = forms.BooleanField(label="Anotar esta compra en Gastos", required=False,
                                      help_text="Al guardar se abre el gasto ya lleno para decir cómo se pagó.")

    def __init__(self, *args, puede_gasto=False, **kwargs):
        super().__init__(*args, **kwargs)
        if not puede_gasto:
            del self.fields["anotar_gasto"]


class SalidaForm(forms.Form):
    cantidad = forms.DecimalField(min_value=Decimal("0.01"), max_digits=10, decimal_places=2,
                                  widget=forms.NumberInput(attrs={**DEC, "min": "0.01", "autofocus": True}))
    fecha = forms.DateField(widget=FECHA)
    usado_por = forms.ModelChoiceField(label="Quién lo usó", queryset=Usuario.objects.none(), required=False,
                                       empty_label="—")
    nota = forms.CharField(required=False, max_length=200)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["usado_por"].queryset = _odontologos()


class AjusteForm(forms.Form):
    conteo = forms.DecimalField(label="Cuánto hay de verdad", min_value=Decimal("0"), max_digits=10, decimal_places=2,
                                widget=forms.NumberInput(attrs={**DEC, "autofocus": True}),
                                help_text="Lo que contaste en el depósito. La diferencia queda anotada.")
    nota = forms.CharField(label="Motivo", max_length=200,
                           widget=forms.TextInput(attrs={"placeholder": "Por ejemplo: conteo de fin de mes, se dañó..."}))
