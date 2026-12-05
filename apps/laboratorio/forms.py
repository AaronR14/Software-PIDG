from django import forms

from apps.cuentas.models import Rol, Usuario

from .models import ADJUNTOS, Laboratorio, OrdenLaboratorio

FECHA = forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d")
HORA = forms.TimeInput(attrs={"type": "time", "step": 900}, format="%H:%M")


class OrdenForm(forms.ModelForm):
    adjuntos = forms.MultipleChoiceField(choices=ADJUNTOS, required=False, label="Se envía",
                                         widget=forms.CheckboxSelectMultiple)

    class Meta:
        model = OrdenLaboratorio
        fields = ["laboratorio", "odontologo", "item_plan", "trabajo", "dientes", "material", "color", "adjuntos",
                  "instrucciones", "fecha_orden", "entrega_fecha", "entrega_hora", "costo", "restar_en_liquidacion"]
        widgets = {
            "trabajo": forms.TextInput(attrs={"list": "lista-trabajos", "autocomplete": "off"}),
            "material": forms.TextInput(attrs={"list": "lista-materiales", "autocomplete": "off"}),
            "dientes": forms.TextInput(attrs={"placeholder": "Ej.: 16 o 11, 21", "inputmode": "numeric"}),
            "color": forms.TextInput(attrs={"placeholder": "Ej.: A2"}),
            "instrucciones": forms.Textarea(attrs={"rows": 4, "placeholder": "Forma, anatomía, márgenes, "
                                                   "translucidez, ajustes… lo que el laboratorio debe saber."}),
            "fecha_orden": FECHA, "entrega_fecha": FECHA, "entrega_hora": HORA,
        }

    def __init__(self, *args, paciente=None, **kwargs):
        super().__init__(*args, **kwargs)
        activos = Laboratorio.objects.filter(activo=True)
        if self.instance.pk:
            activos = Laboratorio.objects.filter(pk=self.instance.laboratorio_id) | activos
        self.fields["laboratorio"].queryset = activos.distinct()
        self.fields["laboratorio"].empty_label = "Elige el laboratorio"
        self.fields["odontologo"].queryset = Usuario.objects.filter(rol=Rol.ODONTOLOGO, is_active=True)
        from apps.clinica.models import ItemPlan

        items = ItemPlan.objects.vigentes().filter(plan__paciente=paciente).exclude(plan__estado="no_aceptado").select_related(
            "prestacion", "plan")
        self.fields["item_plan"].queryset = items
        self.fields["item_plan"].required = False
        self.fields["item_plan"].empty_label = "Ninguno"
        self.fields["item_plan"].label_from_instance = lambda i: (
            f"{i.prestacion.nombre}{f' · {i.diente}' if i.diente else ''} ({i.plan.nombre}, {i.plan.creado_en:%d/%m/%Y})")
        self.fields["item_plan"].help_text = "Para ver la orden junto al tratamiento en el plan."
        self.fields["costo"].widget.attrs.update(step="0.01", min="0")


class CostoForm(forms.ModelForm):
    """Lo administrativo de la orden: lo puede cargar también la recepción."""

    class Meta:
        model = OrdenLaboratorio
        fields = ["costo", "restar_en_liquidacion", "pagada_laboratorio"]
        widgets = {"pagada_laboratorio": FECHA}
        labels = {"pagada_laboratorio": "Pagada al laboratorio el"}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["costo"].widget.attrs.update(step="0.01", min="0")
        self.fields["pagada_laboratorio"].help_text = "Vacío = todavía se le debe al laboratorio."


class EstadoForm(forms.Form):
    estado = forms.CharField()
    fecha = forms.DateField(required=False, widget=FECHA)
    nota = forms.CharField(max_length=250, required=False)


class LaboratorioForm(forms.ModelForm):
    class Meta:
        model = Laboratorio
        fields = ["nombre", "contacto", "telefono", "correo", "direccion", "dias_habituales", "notas", "activo"]
        widgets = {"notas": forms.Textarea(attrs={"rows": 3})}
