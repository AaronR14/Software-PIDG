from django.contrib import admin

from apps.cuentas.admin_utils import AnulableAdmin, AuditadoAdmin

from .models import Laboratorio, OrdenLaboratorio


@admin.register(Laboratorio)
class LaboratorioAdmin(AuditadoAdmin):
    list_display = ("nombre", "contacto", "telefono", "dias_habituales", "activo")
    search_fields = ("nombre",)


@admin.register(OrdenLaboratorio)
class OrdenLaboratorioAdmin(AnulableAdmin):
    list_display = ("pk", "fecha_orden", "paciente", "trabajo", "laboratorio", "odontologo", "anulado")
    list_filter = ("laboratorio",)
    search_fields = ("paciente__nombres", "paciente__apellidos", "trabajo")

    def has_change_permission(self, request, obj=None):
        return False
