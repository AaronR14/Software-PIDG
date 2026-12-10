from django.contrib import admin

from apps.cuentas.admin_utils import AnulableAdmin

from .models import CategoriaGasto, Gasto


@admin.register(CategoriaGasto)
class CategoriaGastoAdmin(admin.ModelAdmin):
    list_display = ("nombre", "activa")


@admin.register(Gasto)
class GastoAdmin(AnulableAdmin):
    list_display = ("fecha", "descripcion", "categoria", "monto", "medio", "de_caja", "anulado")
    list_filter = ("categoria", "medio", "de_caja", "anulado")
    search_fields = ("descripcion", "proveedor", "referencia")
    date_hierarchy = "fecha"
