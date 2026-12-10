from django.contrib import admin

from apps.cuentas.admin_utils import AnulableAdmin, AuditadoAdmin

from .models import Material, Movimiento


@admin.register(Material)
class MaterialAdmin(AuditadoAdmin):
    list_display = ("nombre", "categoria", "existencia", "unidad", "minimo", "proveedor", "activo")
    list_filter = ("activo", "categoria")
    search_fields = ("nombre", "proveedor")
    readonly_fields = ("existencia", "creado_por", "creado_en")


@admin.register(Movimiento)
class MovimientoAdmin(AnulableAdmin):
    list_display = ("fecha", "material", "tipo", "cantidad", "creado_por", "anulado")
    list_filter = ("tipo", "anulado")
    search_fields = ("material__nombre", "nota")

    def has_change_permission(self, request, obj=None):
        return False  # se corrige anulando y registrando de nuevo desde Inventario
