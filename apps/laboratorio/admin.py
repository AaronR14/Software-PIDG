from django.contrib import admin

from apps.cuentas.admin_utils import AnulableAdmin, AuditadoAdmin

from .models import Laboratorio, MovimientoOrden, OrdenLaboratorio


@admin.register(Laboratorio)
class LaboratorioAdmin(AuditadoAdmin):
    list_display = ("nombre", "contacto", "telefono", "dias_habituales", "activo")
    search_fields = ("nombre",)


class MovimientoInline(admin.TabularInline):
    model = MovimientoOrden
    extra = 0
    can_delete = False
    readonly_fields = ("de", "a", "fecha", "nota", "creado_por", "creado_en")

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(OrdenLaboratorio)
class OrdenLaboratorioAdmin(AnulableAdmin):
    list_display = ("pk", "fecha_orden", "paciente", "trabajo", "laboratorio", "odontologo", "estado", "costo",
                    "anulado")
    list_filter = ("estado", "laboratorio")
    search_fields = ("paciente__nombres", "paciente__apellidos", "trabajo")
    inlines = [MovimientoInline]
