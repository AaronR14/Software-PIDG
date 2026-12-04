"""Formulario de los anexos por especialidad.

Los campos sueltos salen de `campos_anexos.py` (igual que la ficha). La tabla
de conductos y el periodontograma se leen aparte porque son tablas.
"""

import json
from decimal import Decimal, InvalidOperation

from django import forms
from django.utils import timezone

from . import campos_anexos, fdi, periodontograma
from .forms import FichaDinamicaForm


class AnexoForm(FichaDinamicaForm):
    def __init__(self, *args, config, dientes=None, inicial=None, diente_inicial=None, **kwargs):
        super().__init__(*args, secciones=config.secciones, inicial=inicial, **kwargs)
        self.config = config
        inicial = inicial or {}
        self.fields["fecha"] = forms.DateField(
            label="Fecha", initial=timezone.localdate, widget=forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
        )
        if config.diente != "no":
            opciones = sorted(dientes or fdi.DIENTES_VALIDOS)
            self.fields["diente"] = forms.TypedChoiceField(
                label="Diente (FDI)", coerce=int, required=config.diente == "obligatorio", empty_value=None,
                choices=[("", "—")] + [(d, d) for d in opciones], initial=diente_inicial,
            )
        self.conductos_iniciales = list(inicial.get("conductos") or [])
        self.perio_inicial = inicial.get("periodontograma") or periodontograma.vacio()

    # ------------------------------------------------------------ conductos

    def filas_conductos(self):
        """Filas para la plantilla: lo que llegó por POST, o lo anterior, más filas vacías hasta completar."""
        if self.is_bound:
            filas = self._conductos_de_post(validar=False)
        else:
            filas = list(self.conductos_iniciales)
        objetivo = max(campos_anexos.FILAS_CONDUCTO, len(filas) + 1)
        filas += [{} for _ in range(objetivo - len(filas))]
        return filas

    def _conductos_de_post(self, validar=True):
        filas = []
        i = 0
        while f"conducto-{i}-nombre" in self.data:
            fila = {}
            for clave, etiqueta, tipo, _ in campos_anexos.COLUMNAS_CONDUCTO:
                valor = (self.data.get(f"conducto-{i}-{clave}") or "").strip()[:60]
                if not valor:
                    continue
                if tipo == "numero" and validar:
                    try:
                        n = Decimal(valor.replace(",", "."))
                    except InvalidOperation:
                        raise forms.ValidationError(f"Conducto {i + 1}: «{valor}» en {etiqueta} no es un número.")
                    if not 0 < n < 50:
                        raise forms.ValidationError(f"Conducto {i + 1}: {etiqueta} fuera de rango.")
                    valor = str(n.normalize())
                if tipo == "opcion" and validar and valor not in campos_anexos.METODOS_LONGITUD:
                    raise forms.ValidationError(f"Conducto {i + 1}: método inválido.")
                fila[clave] = valor
            if fila:
                filas.append(fila)
            i += 1
            if i > 12:
                break
        return filas

    # --------------------------------------------------------- validación

    def clean(self):
        datos = super().clean()
        if self.config.conductos:
            try:
                self.conductos = self._conductos_de_post()
            except forms.ValidationError as e:
                self.add_error(None, e)
        if self.config.periodontograma:
            try:
                self.perio = periodontograma.limpiar(self.data.get("periodontograma", ""))
            except ValueError as e:
                self.add_error(None, str(e))
                self.perio_inicial = self.data.get("periodontograma") or self.perio_inicial
        return datos

    def perio_json(self):
        """El periodontograma para pintar la pantalla (lo enviado si hubo un error)."""
        valor = self.perio_inicial
        if self.is_bound and self.data.get("periodontograma"):
            valor = self.data["periodontograma"]
        if isinstance(valor, str):
            try:
                return json.loads(valor)
            except ValueError:
                return periodontograma.vacio()
        return valor

    def datos(self):
        datos = super().datos()
        datos.pop("diente", None)
        datos.pop("fecha", None)
        datos.pop("conductos", None)
        datos.pop("periodontograma", None)
        if self.config.conductos and self.conductos:
            datos["conductos"] = self.conductos
        if self.config.periodontograma:
            datos["periodontograma"] = self.perio
        return datos
