"""Buscador de pacientes para formularios (citas, controles).

Con miles de pacientes una lista desplegable es lenta de cargar y de usar.
Este campo muestra un cuadro de texto: al escribir pide al servidor los
primeros resultados (`pacientes:buscar`) y guarda el elegido en un campo
oculto, que es lo que se envía. También permite registrar un paciente nuevo
sin salir del formulario (`pacientes:nuevo_rapido`).
"""

from django import forms
from django.template.loader import render_to_string
from django.urls import reverse
from django.utils.safestring import mark_safe


class BuscadorPaciente(forms.Widget):
    template_name = "pacientes/_buscador_paciente.html"

    def get_context(self, name, value, attrs):
        from .models import Paciente

        contexto = super().get_context(name, value, attrs)
        paciente = None
        if value not in (None, ""):
            pk = value.pk if isinstance(value, Paciente) else value
            if str(pk).isdigit():
                paciente = Paciente.objects.filter(pk=pk).first()
        contexto["paciente"] = paciente
        contexto["url_buscar"] = reverse("pacientes:buscar")
        contexto["url_nuevo"] = reverse("pacientes:nuevo_rapido")
        return contexto

    def _render(self, template_name, context, renderer=None):
        # La plantilla vive en templates/ del proyecto, no en las de formularios de Django.
        return mark_safe(render_to_string(template_name, context))

    def format_value(self, value):
        if value is None or value == "":
            return ""
        return str(getattr(value, "pk", value))


def detalle_paciente(paciente):
    """Lo que se muestra bajo el nombre en el buscador: cédula y teléfono."""
    return " · ".join(p for p in (paciente.cedula or "", paciente.telefono) if p)
