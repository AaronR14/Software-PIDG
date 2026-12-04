from django.contrib import admin

from apps.cuentas.admin_utils import AuditadoAdmin

from .models import Paciente


@admin.register(Paciente)
class PacienteAdmin(AuditadoAdmin):
    list_display = ("apellidos", "nombres", "cedula", "telefono", "activo")
    search_fields = ("nombres", "apellidos", "cedula", "telefono")
    list_filter = ("activo",)

    def has_delete_permission(self, request, obj=None):
        return False
