"""Formularios de la ficha clínica.

Antecedentes y examen se construyen solos a partir de `campos_ficha.py`, así
que cambiar los campos no requiere tocar este archivo.
"""

from django import forms
from django.conf import settings
from django.utils import timezone

from . import campos_ficha, fdi
from .models import Archivo, Evolucion, RegistroOdontograma, TipoArchivo

SI_NO_OPCIONES = [("si", "Sí"), ("no", "No"), ("", "Sin dato")]


class FichaDinamicaForm(forms.Form):
    """Formulario armado con las secciones de `campos_ficha`.

    `cleaned_data` se guarda tal cual en `datos`. Las claves que ya no están
    configuradas pero existían en los datos anteriores se conservan.
    """

    def __init__(self, *args, secciones, inicial=None, **kwargs):
        super().__init__(*args, initial=dict(inicial or {}), **kwargs)
        self.secciones = secciones
        self._anteriores = dict(inicial or {})
        for seccion in secciones:
            for c in seccion.campos:
                for nombre, campo in self._campos_de(c):
                    self.fields[nombre] = campo

    @staticmethod
    def _campos_de(c):
        comunes = dict(label=c.etiqueta, required=False, help_text=c.ayuda)
        if c.tipo == campos_ficha.SI_NO:
            yield c.clave, forms.ChoiceField(choices=SI_NO_OPCIONES, widget=forms.RadioSelect, **comunes)
            yield f"{c.clave}_detalle", forms.CharField(
                label=f"{c.etiqueta}: detalle", required=False, max_length=500,
                widget=forms.TextInput(attrs={"placeholder": "Detalle"}),
            )
        elif c.tipo == "texto_largo":
            yield c.clave, forms.CharField(widget=forms.Textarea(attrs={"rows": 2}), max_length=5000, **comunes)
        elif c.tipo == "opcion":
            opciones = [("", "—")] + [(o, o) for o in c.opciones]
            yield c.clave, forms.ChoiceField(choices=opciones, **comunes)
        elif c.tipo == "numero":
            yield c.clave, forms.DecimalField(max_digits=8, decimal_places=2, **comunes)
        elif c.tipo == "fecha":
            yield c.clave, forms.DateField(widget=forms.DateInput(attrs={"type": "date"}), **comunes)
        else:
            yield c.clave, forms.CharField(max_length=500, **comunes)

    def grupos(self):
        """Para la plantilla: [(titulo, [(campo, campo_detalle_o_None), ...]), ...]."""
        salida = []
        for seccion in self.secciones:
            filas = []
            for c in seccion.campos:
                detalle = self[f"{c.clave}_detalle"] if c.tipo == campos_ficha.SI_NO else None
                filas.append((self[c.clave], detalle))
            salida.append((seccion.titulo, filas))
        return salida

    def datos(self):
        """Diccionario listo para guardar en JSON."""
        datos = dict(self._anteriores)
        for nombre, valor in self.cleaned_data.items():
            if valor is None or valor == "":
                datos.pop(nombre, None)
            elif hasattr(valor, "isoformat"):
                datos[nombre] = valor.isoformat()
            elif not isinstance(valor, str):
                datos[nombre] = str(valor.normalize() if hasattr(valor, "normalize") else valor)
            else:
                datos[nombre] = valor.strip()
        return datos


class ExamenFechaForm(forms.Form):
    fecha = forms.DateField(initial=timezone.localdate, widget=forms.DateInput(attrs={"type": "date"}))


class EvolucionForm(forms.ModelForm):
    class Meta:
        model = Evolucion
        fields = ["fecha", "cita", "texto"]
        widgets = {
            "fecha": forms.DateTimeInput(attrs={"type": "datetime-local"}, format="%Y-%m-%dT%H:%M"),
            "texto": forms.Textarea(attrs={"rows": 5, "placeholder": "Qué se hizo, anestesia, materiales, indicaciones, próximo paso."}),
        }

    def __init__(self, *args, paciente, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["fecha"].input_formats = ["%Y-%m-%dT%H:%M"]
        self.fields["cita"].queryset = paciente.citas.order_by("-inicio")
        self.fields["cita"].required = False
        self.fields["cita"].label_from_instance = lambda c: timezone.localtime(c.inicio).strftime("%d/%m/%Y %H:%M") + (f" · {c.motivo}" if c.motivo else "")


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
            [("", "—")] + [(h.nombre, h.nombre) for h in campos_ficha.HALLAZGOS] + [("otro", "Otro…")]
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
