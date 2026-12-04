from django.contrib import admin

from apps.cuentas.admin_utils import AnulableAdmin

from .models import Pago


@admin.register(Pago)
class PagoAdmin(AnulableAdmin):
    list_display = ("fecha", "paciente", "monto", "medio", "anulado")
    list_filter = ("medio", "anulado")
    date_hierarchy = "fecha"
    search_fields = ("paciente__nombres", "paciente__apellidos", "referencia")
    autocomplete_fields = ("paciente",)
