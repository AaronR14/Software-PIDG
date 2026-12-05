from django.contrib import admin

from apps.cuentas.admin_utils import AnulableAdmin, AuditadoAdmin

from .models import Tecnico, OrdenTecnico


@admin.register(Tecnico)
class TecnicoAdmin(AuditadoAdmin):
    list_display = ("nombre", "contacto", "telefono", "dias_habituales", "activo")
    search_fields = ("nombre",)


@admin.register(OrdenTecnico)
class OrdenTecnicoAdmin(AnulableAdmin):
    list_display = ("pk", "fecha_orden", "paciente", "trabajo", "tecnico", "odontologo", "anulado")
    list_filter = ("tecnico",)
    search_fields = ("paciente__nombres", "paciente__apellidos", "trabajo")

    def has_change_permission(self, request, obj=None):
        return False
