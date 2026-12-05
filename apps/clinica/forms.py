"""Formularios de la ficha clínica.

Antecedentes y examen se construyen solos a partir de `campos_ficha.py`, así
que cambiar los campos no requiere tocar este archivo.
"""

from decimal import ROUND_HALF_UP, Decimal

from django import forms
from django.conf import settings
from django.utils import timezone

from apps.controles.intervalos import Unidad
from apps.cuentas.formato import fecha_hora

from . import campos_ficha, fdi
from .models import (
    Anexo, Archivo, EstadoItem, EstadoPlan, Evolucion, HallazgoOdontograma, ItemPlan, MaterialCasaDental,
    PlanTratamiento, Prestacion,
    leer_si_no,
    RegistroOdontograma,
    TipoArchivo,
)

SI_NO_OPCIONES = [("si", "Sí"), ("no", "No"), ("", "Sin dato")]


class FichaDinamicaForm(forms.Form):
    """Formulario armado con las secciones de `campos_ficha`.

    `cleaned_data` se guarda tal cual en `datos`. Las claves que ya no están
    configuradas pero existían en los datos anteriores se conservan.
    """

    def __init__(self, *args, secciones, inicial=None, **kwargs):
        inicial = dict(inicial or {})
        self._anteriores = dict(inicial)
        for seccion in secciones:
            for c in seccion.campos:
                if c.tipo == campos_ficha.SI_NO and c.clave in inicial:
                    # Un texto suelto de antes se muestra como Sí/No + detalle.
                    inicial[c.clave], inicial[f"{c.clave}_detalle"] = leer_si_no(inicial, c.clave)
        super().__init__(*args, initial=inicial, **kwargs)
        self.secciones = secciones
        for seccion in secciones:
            for c in seccion.campos:
                for nombre, campo in self._campos_de(c):
                    self.fields[nombre] = campo

    def clean(self):
        datos = super().clean()
        for seccion in self.secciones:
            for c in seccion.campos:
                if (c.tipo == campos_ficha.SI_NO and c.detalle_obligatorio and datos.get(c.clave) == "si"
                        and not (datos.get(f"{c.clave}_detalle") or "").strip()):
                    self.add_error(f"{c.clave}_detalle", "Indica cuál.")
        return datos

    @staticmethod
    def _campos_de(c):
        comunes = dict(label=c.etiqueta, required=False, help_text=c.ayuda)
        if c.tipo == campos_ficha.SI_NO:
            yield c.clave, forms.ChoiceField(choices=SI_NO_OPCIONES, widget=forms.RadioSelect, **comunes)
            yield f"{c.clave}_detalle", forms.CharField(
                label=f"{c.etiqueta}: detalle", required=False, max_length=500,
                widget=forms.TextInput(attrs={"placeholder": c.detalle, "data-obligatorio": "1" if c.detalle_obligatorio else "0"}),
            )
        elif c.tipo == "texto_largo":
            yield c.clave, forms.CharField(widget=forms.Textarea(attrs={"rows": 2}), max_length=5000, **comunes)
        elif c.tipo == "opcion":
            opciones = [("", "—")] + [(o, o) for o in c.opciones]
            yield c.clave, forms.ChoiceField(choices=opciones, **comunes)
        elif c.tipo == "varias":
            yield c.clave, forms.MultipleChoiceField(
                choices=[(o, o) for o in c.opciones], widget=forms.CheckboxSelectMultiple, **comunes,
            )
        elif c.tipo == "numero":
            yield c.clave, forms.DecimalField(max_digits=8, decimal_places=2, **comunes)
        elif c.tipo == "fecha":
            yield c.clave, forms.DateField(widget=forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"), **comunes)
        else:
            yield c.clave, forms.CharField(max_length=500, **comunes)

    def grupos(self):
        """Para la plantilla: [(titulo, [(campo, campo_detalle_o_None), ...]), ...]."""
        salida = []
        for seccion in self.secciones:
            filas = []
            for c in seccion.campos:
                if c.clave not in self.fields:
                    continue
                detalle = self[f"{c.clave}_detalle"] if c.tipo == campos_ficha.SI_NO else None
                filas.append((self[c.clave], detalle))
            salida.append((seccion.titulo, filas))
        return salida

    def datos(self):
        """Diccionario listo para guardar en JSON."""
        datos = dict(self._anteriores)
        for nombre, valor in self.cleaned_data.items():
            if valor is None or valor == "" or valor == []:
                datos.pop(nombre, None)
            elif isinstance(valor, list):
                datos[nombre] = list(valor)
            elif hasattr(valor, "isoformat"):
                datos[nombre] = valor.isoformat()
            elif not isinstance(valor, str):
                datos[nombre] = str(valor.normalize() if hasattr(valor, "normalize") else valor)
            else:
                datos[nombre] = valor.strip()
        return datos


class ExamenFechaForm(forms.Form):
    fecha = forms.DateField(initial=timezone.localdate, widget=forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"))


def items_pendientes(paciente):
    """Ítems que se pueden marcar como realizados en una sesión."""
    return (ItemPlan.objects.vigentes()
            .filter(plan__paciente=paciente, estado=EstadoItem.PENDIENTE)
            .exclude(plan__estado__in=[EstadoPlan.NO_ACEPTADO, EstadoPlan.TERMINADO])
            .select_related("plan", "prestacion")
            .order_by("plan__creado_en", "fase", "orden", "id"))


def etiqueta_item(item):
    donde = f" · diente {item.diente}{item.caras}" if item.diente else ""
    return f"{item.plan.nombre} · fase {item.fase} · {item.prestacion.nombre}{donde}"


class EvolucionForm(forms.ModelForm):
    revisar_anexos = forms.ModelMultipleChoiceField(
        label="Anexos de la ficha", required=False, queryset=None, widget=forms.CheckboxSelectMultiple,
        help_text="Marca cada anexo para confirmar que sigue al día. Si cambió algo, actualízalo.",
    )
    items = forms.ModelMultipleChoiceField(
        label="Ítems del plan realizados en esta sesión", required=False, queryset=ItemPlan.objects.none(),
        widget=forms.CheckboxSelectMultiple,
        help_text="Se marcan como realizados, pasan a la cuenta del paciente y actualizan el odontograma.",
    )

    class Meta:
        model = Evolucion
        fields = ["fecha", "cita", "items", "texto"]
        widgets = {
            "fecha": forms.DateTimeInput(attrs={"type": "datetime-local"}, format="%Y-%m-%dT%H:%M"),
            "texto": forms.Textarea(attrs={"rows": 5, "placeholder": "Qué se hizo, anestesia, materiales, indicaciones, próximo paso."}),
        }

    def __init__(self, *args, paciente, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["fecha"].input_formats = ["%Y-%m-%dT%H:%M"]
        self.fields["cita"].queryset = paciente.citas.order_by("-inicio")
        self.fields["cita"].required = False
        self.fields["cita"].label_from_instance = lambda c: fecha_hora(c.inicio) + (f" · {c.motivo}" if c.motivo else "")
        self.paciente = paciente
        self.anexos_vigentes = Anexo.vigentes_de(paciente)
        self.fields["revisar_anexos"].queryset = paciente.anexos.vigentes()
        if not self.anexos_vigentes:
            del self.fields["revisar_anexos"]
        self.fields["items"].queryset = items_pendientes(paciente)
        self.fields["items"].label_from_instance = etiqueta_item
        if not self.fields["items"].queryset.exists():
            del self.fields["items"]


    def clean(self):
        datos = super().clean()
        self.anexos_revisados = []
        if "revisar_anexos" not in self.fields:
            return datos
        marcados = {a.pk for a in datos.get("revisar_anexos") or []}
        fecha = datos.get("fecha")
        dia = timezone.localtime(fecha).date() if fecha else timezone.localdate()
        pendientes = []
        # Se vuelve a leer: si en otra pestaña se actualizó un anexo hoy, ya cuenta como revisado.
        for anexo in Anexo.vigentes_de(self.paciente):
            if anexo.pk in marcados or anexo.fecha >= dia:
                self.anexos_revisados.append(anexo)
            else:
                pendientes.append(anexo.titulo)
        if pendientes:
            self.add_error("revisar_anexos", "Corrobora que estos anexos siguen al día (o actualízalos): "
                           + ", ".join(pendientes) + ".")
        return datos


class AnularForm(forms.Form):
    motivo = forms.CharField(label="Motivo de la anulación", max_length=500,
                             widget=forms.TextInput(attrs={"placeholder": "Motivo (obligatorio)"}))


# ---------------------------------------------------------------- archivos

EXTENSIONES = {".jpg", ".jpeg", ".png", ".gif", ".webp", ".heic", ".bmp", ".tif", ".tiff", ".pdf", ".dcm"}


class ArchivoForm(forms.ModelForm):
    class Meta:
        model = Archivo
        fields = ["tipo", "archivo", "descripcion", "evolucion"]

    def __init__(self, *args, paciente, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["evolucion"].queryset = paciente.evoluciones.vigentes()
        self.fields["evolucion"].required = False
        self.fields["evolucion"].label = "Sesión (opcional)"
        self.fields["evolucion"].label_from_instance = (
            lambda e: f"{timezone.localtime(e.fecha):%d/%m/%Y} · {e.texto[:40]}"
        )
        self.fields["tipo"].choices = TipoArchivo.choices
        self.fields["archivo"].help_text = (
            f"Imágenes, PDF o DICOM. Máximo {settings.CLINICA_MAX_ARCHIVO_MB} MB."
        )

    def clean_archivo(self):
        f = self.cleaned_data["archivo"]
        nombre = f.name.lower()
        if not any(nombre.endswith(ext) for ext in EXTENSIONES):
            raise forms.ValidationError("Tipo de archivo no permitido. Usa imágenes, PDF o DICOM.")
        if f.size > settings.CLINICA_MAX_ARCHIVO_MB * 1024 * 1024:
            raise forms.ValidationError(f"El archivo pasa de {settings.CLINICA_MAX_ARCHIVO_MB} MB.")
        return f


# ------------------------------------------------------------- odontograma


class RegistroOdontogramaForm(forms.ModelForm):
    caras_marcadas = forms.MultipleChoiceField(
        label="Caras", required=False, choices=list(fdi.CARAS.items()),
        widget=forms.CheckboxSelectMultiple, help_text="Ninguna = diente completo.",
    )
    hallazgo = forms.ChoiceField(label="Hallazgo")
    hallazgo_otro = forms.CharField(label="Otro hallazgo", required=False, max_length=100,
                                    help_text="Solo si no está en la lista.")

    class Meta:
        model = RegistroOdontograma
        fields = ["diente", "tipo", "hallazgo", "notas"]
        widgets = {"notas": forms.TextInput()}

    def __init__(self, *args, dientes, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["diente"] = forms.TypedChoiceField(
            label="Diente (FDI)", coerce=int, choices=[("", "—")] + [(d, d) for d in sorted(dientes)],
        )
        self.fields["hallazgo"].choices = (
            [("", "—")] + HallazgoOdontograma.opciones() + [("otro", "Otro…")]
        )
        self.order_fields(["diente", "caras_marcadas", "tipo", "hallazgo", "hallazgo_otro", "notas"])

    def clean(self):
        datos = super().clean()
        if datos.get("hallazgo") == "otro":
            otro = (datos.get("hallazgo_otro") or "").strip()
            if not otro:
                self.add_error("hallazgo_otro", "Escribe el hallazgo.")
            datos["hallazgo"] = otro
        return datos

    def save(self, commit=True):
        obj = super().save(commit=False)
        obj.hallazgo = self.cleaned_data["hallazgo"]
        obj.caras = fdi.normalizar_caras("".join(self.cleaned_data.get("caras_marcadas") or []))
        if commit:
            obj.save()
        return obj


# ------------------------------------------------------ plan de tratamiento

CENTAVO = Decimal("0.01")


def _porcentaje(base, pct):
    return (base * pct / Decimal(100)).quantize(CENTAVO, rounding=ROUND_HALF_UP)


class PlanForm(forms.ModelForm):
    class Meta:
        model = PlanTratamiento
        fields = ["nombre", "tipo", "profesional", "notas"]
        labels = {"profesional": "Odontólogo"}
        widgets = {"notas": forms.Textarea(attrs={"rows": 2, "placeholder": "Sale en el presupuesto impreso."})}

    def __init__(self, *args, **kwargs):
        from apps.agenda.forms import odontologos

        super().__init__(*args, **kwargs)
        self.fields["profesional"].queryset = odontologos()
        self.fields["tipo"].help_text = "Alternativo: otra opción para el mismo paciente (p. ej. corona vs. resina)."


def preparar_control(form, ayuda):
    """Campos «Control a los [cantidad] [unidad]» de un formulario (se dibujan juntos en una fila)."""
    cantidad, unidad = form.fields["control_cantidad"], form.fields["control_unidad"]
    cantidad.label = "Control a los"
    cantidad.required = False
    cantidad.widget.attrs.update({"min": 1, "max": 365, "placeholder": "Sin control", "data-cantidad": ""})
    cantidad.help_text = ayuda
    unidad.label = "Unidad"
    unidad.required = False
    unidad.widget.attrs.update({"data-unidad": ""})


class ConControl:
    """Para formularios con `preparar_control`: sin unidad (formularios viejos, pruebas) se toman meses."""

    def clean_control_unidad(self):
        return self.cleaned_data.get("control_unidad") or Unidad.MESES


class ItemPlanForm(ConControl, forms.ModelForm):
    caras_marcadas = forms.MultipleChoiceField(
        label="Caras", required=False, choices=list(fdi.CARAS.items()), widget=forms.CheckboxSelectMultiple,
    )
    descuento_pct = forms.DecimalField(
        label="o descuento en %", required=False, min_value=0, max_value=100, max_digits=5, decimal_places=2,
    )

    class Meta:
        model = ItemPlan
        fields = ["prestacion", "fase", "diente", "cantidad", "precio_unitario", "descuento",
                  "control_cantidad", "control_unidad"]
        labels = {"prestacion": "Tratamiento", "precio_unitario": "Precio unitario", "descuento": "Descuento (monto)",
                  "control_cantidad": "Control a los"}

    def __init__(self, *args, dientes, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["prestacion"].queryset = Prestacion.objects.filter(activo=True)
        self.fields["prestacion"].label_from_instance = (
            lambda p: f"{p.categoria} · {p.nombre} · {p.precio:.2f}" if p.categoria else f"{p.nombre} · {p.precio:.2f}"
        )
        self.fields["diente"] = forms.TypedChoiceField(
            label="Diente (FDI)", coerce=int, required=False, empty_value=None,
            choices=[("", "Boca completa")] + [(d, d) for d in sorted(dientes)],
        )
        self.fields["precio_unitario"].required = False
        self.fields["precio_unitario"].help_text = "Vacío = precio de lista."
        self.fields["descuento"].required = False
        self.fields["fase"].help_text = "1, 2, 3… (p. ej. 1 urgencia, 2 restauraciones, 3 prótesis)."
        preparar_control(self, "Se llena con lo de la lista de precios; cámbialo si este paciente lo necesita "
                               "distinto. Vacío = no se le programa control. Al marcarlo realizado, el paciente "
                               "entra en Controles.")
        self.order_fields(["prestacion", "fase", "diente", "caras_marcadas", "cantidad", "precio_unitario",
                           "descuento", "descuento_pct", "control_cantidad", "control_unidad"])

    def clean(self):
        datos = super().clean()
        prestacion = datos.get("prestacion")
        caras = fdi.normalizar_caras("".join(datos.get("caras_marcadas") or []))
        if prestacion and prestacion.por_diente and not datos.get("diente"):
            self.add_error("diente", "Este tratamiento es por diente: indica cuál.")
        if prestacion and not prestacion.usa_caras:
            caras = ""
        if caras and not datos.get("diente"):
            self.add_error("caras_marcadas", "Indica el diente para marcar caras.")
        datos["caras"] = caras
        if datos.get("precio_unitario") is None and prestacion:
            datos["precio_unitario"] = prestacion.precio
        bruto = (datos.get("precio_unitario") or 0) * (datos.get("cantidad") or 1)
        if datos.get("descuento_pct"):
            if datos.get("descuento"):
                self.add_error("descuento_pct", "Usa monto o porcentaje, no los dos.")
            else:
                datos["descuento"] = _porcentaje(bruto, datos["descuento_pct"])
        datos["descuento"] = datos.get("descuento") or Decimal("0")
        if datos["descuento"] > bruto:
            self.add_error("descuento", "El descuento no puede ser mayor que el precio.")
        return datos

    def save(self, commit=True):
        obj = super().save(commit=False)
        obj.caras = self.cleaned_data["caras"]
        obj.precio_unitario = self.cleaned_data["precio_unitario"]
        obj.descuento = self.cleaned_data["descuento"]
        obj.control_cantidad = self.cleaned_data.get("control_cantidad") or 0  # vacío = sin control
        if commit:
            obj.save()
        return obj


class DescuentoPlanForm(forms.Form):
    """Descuento a todo el plan, repartido entre los ítems pendientes.

    Se reparte en los ítems (y no en un campo aparte del plan) para que la
    cuenta del paciente, que suma lo realizado, ya lleve el descuento.
    Reemplaza el descuento que tuvieran esos ítems.
    """

    porcentaje = forms.DecimalField(label="Porcentaje", required=False, min_value=0, max_value=100,
                                    max_digits=5, decimal_places=2)
    monto = forms.DecimalField(label="o monto total", required=False, min_value=0,
                               max_digits=12, decimal_places=2)

    def __init__(self, *args, plan, **kwargs):
        super().__init__(*args, **kwargs)
        self.items = list(plan.items_vigentes().filter(estado=EstadoItem.PENDIENTE))

    def clean(self):
        datos = super().clean()
        monto, pct = datos.get("monto"), datos.get("porcentaje")
        if monto is not None and pct is not None:
            raise forms.ValidationError("Usa porcentaje o monto, no los dos.")
        if monto is None and pct is None:
            raise forms.ValidationError("Indica un porcentaje o un monto.")
        if not self.items:
            raise forms.ValidationError("No hay ítems pendientes a los que aplicar el descuento.")
        bruto = sum((i.bruto for i in self.items), Decimal("0"))
        if monto is not None and monto > bruto:
            raise forms.ValidationError(f"El descuento no puede pasar de {bruto:.2f} (lo pendiente).")
        return datos

    def repartir(self):
        """{item: descuento} sin guardar. El redondeo sobrante va al ítem más caro."""
        pct, monto = self.cleaned_data.get("porcentaje"), self.cleaned_data.get("monto")
        bruto = sum((i.bruto for i in self.items), Decimal("0"))
        if pct is not None:
            return {i: _porcentaje(i.bruto, pct) for i in self.items}
        reparto = {i: (monto * i.bruto / bruto).quantize(CENTAVO, rounding=ROUND_HALF_UP) if bruto else Decimal("0")
                   for i in self.items}
        resto = monto - sum(reparto.values())
        if resto:
            mayor = max(self.items, key=lambda i: i.bruto)
            reparto[mayor] += resto
        return reparto

    def aplicar(self):
        for item, descuento in self.repartir().items():
            item.descuento = min(max(descuento, Decimal("0")), item.bruto)
            item.save(update_fields=["descuento"])
        return len(self.items)


# ------------------------------------------------------- lista de precios


class PrestacionForm(ConControl, forms.ModelForm):
    hallazgo_odontograma = forms.ChoiceField(label="Marca en el odontograma", required=False)

    class Meta:
        model = Prestacion
        fields = ["nombre", "categoria", "codigo", "precio", "por_diente", "usa_caras", "hallazgo_odontograma",
                  "control_cantidad", "control_unidad", "activo"]
        labels = {"por_diente": "Se cobra por diente", "usa_caras": "Pide las caras del diente (resinas, sellantes…)",
                  "activo": "Activa (se puede usar en planes nuevos)"}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["hallazgo_odontograma"].choices = (
            [("", "No marca nada")] + HallazgoOdontograma.opciones()
        )
        self.fields["hallazgo_odontograma"].help_text = "Al realizarla en un diente, el odontograma lo muestra así."
        actual = self.instance.hallazgo_odontograma
        if actual and (actual, actual) not in self.fields["hallazgo_odontograma"].choices:
            self.fields["hallazgo_odontograma"].choices.append((actual, actual))
        categorias = Prestacion.objects.exclude(categoria="").values_list("categoria", flat=True).distinct()
        self.fields["categoria"].widget = forms.TextInput(attrs={"list": "categorias"})
        self.fields["categoria"].help_text = "Elige una existente o escribe una nueva."
        self.categorias = sorted(set(categorias))
        self.fields["por_diente"].help_text = ""
        self.fields["usa_caras"].help_text = ""
        self.fields["codigo"].required = False
        self.fields["codigo"].help_text = "Opcional. Sirve para actualizar la lista con un archivo CSV."
        preparar_control(self, "Al realizarlo, el paciente entra en Controles pasado este tiempo (p. ej. limpieza: "
                               "6 meses). Vacío = no pide control. En cada plan se puede cambiar por paciente.")

    def clean_codigo(self):
        return (self.cleaned_data.get("codigo") or "").strip() or None


# ------------------------------------------------- hallazgos del odontograma


class HallazgoForm(forms.ModelForm):
    class Meta:
        model = HallazgoOdontograma
        fields = ["nombre", "simbolo", "color", "abrev", "orden", "activo"]
        widgets = {"simbolo": forms.RadioSelect, "color": forms.RadioSelect}
        labels = {"orden": "Orden en la lista", "activo": "Activo (se ofrece al registrar)"}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["orden"].help_text = "Los números más bajos salen primero."
        self.fields["activo"].help_text = ""
        self.nombre_bloqueado = bool(self.instance.pk and self.instance.en_uso())
        if self.nombre_bloqueado:
            self.fields["nombre"].disabled = True
            self.fields["nombre"].help_text = (
                "Ya está usado en odontogramas o en la lista de precios, así que no se renombra. "
                "Si necesitas otro nombre, crea un hallazgo nuevo y desactiva este."
            )

    def clean_nombre(self):
        nombre = " ".join((self.cleaned_data.get("nombre") or "").split())
        if nombre.lower() == "otro":
            raise forms.ValidationError("Ese nombre está reservado.")
        repetido = HallazgoOdontograma.objects.filter(nombre__iexact=nombre).exclude(pk=self.instance.pk)
        if repetido.exists():
            raise forms.ValidationError("Ya existe un hallazgo con ese nombre.")
        return nombre

    def clean_abrev(self):
        return (self.cleaned_data.get("abrev") or "").strip()

    def clean(self):
        datos = super().clean()
        if datos.get("simbolo") == "texto" and not datos.get("abrev"):
            self.add_error("abrev", "Con «solo la abreviatura» hace falta escribirla.")
        return datos


# ------------------------------------------------- materiales de casa dental


class MaterialCasaDentalForm(forms.ModelForm):
    """Material especial de casa dental para un tratamiento del plan (se cobra al paciente)."""

    class Meta:
        model = MaterialCasaDental
        fields = ["item", "descripcion", "casa_dental", "monto", "fecha", "odontologo"]
        labels = {"item": "Tratamiento", "descripcion": "Material", "monto": f"Monto ({settings.CONSULTORIO_MONEDA})"}
        widgets = {
            "fecha": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
            "descripcion": forms.TextInput(attrs={"placeholder": "p. ej. Corona de zirconio, implante…"}),
            "casa_dental": forms.TextInput(attrs={"placeholder": "Dónde se compró", "list": "casas-dentales"}),
        }

    def __init__(self, *args, plan, **kwargs):
        from apps.agenda.forms import odontologos

        super().__init__(*args, **kwargs)
        self.fields["item"].queryset = plan.items_vigentes().select_related("prestacion")
        self.fields["item"].label_from_instance = lambda i: f"Fase {i.fase} · {i}"
        self.fields["odontologo"].queryset = odontologos()
        self.fields["odontologo"].help_text = "Quien hace el tratamiento: se le descuenta en su liquidación."
        self.fields["monto"].help_text = "Lo que costó en la casa dental. Se suma al cobro del paciente."
