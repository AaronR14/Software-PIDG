from django.contrib import admin

from apps.cuentas.admin_utils import AuditadoAdmin

from .models import Cita


@admin.register(Cita)
class CitaAdmin(AuditadoAdmin):
    list_display = ("inicio", "paciente", "estado", "plan")
    list_filter = ("estado",)
    date_hierarchy = "inicio"
    search_fields = ("paciente__nombres", "paciente__apellidos", "paciente__cedula")
    autocomplete_fields = ("paciente",)

    def has_delete_permission(self, request, obj=None):
        return False
