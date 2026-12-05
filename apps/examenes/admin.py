from django.contrib import admin

from apps.cuentas.admin_utils import AnulableAdmin, AuditadoAdmin

from .models import Examen, OrdenExamenes


@admin.register(Examen)
class ExamenAdmin(AuditadoAdmin):
    list_display = ("nombre", "categoria", "preoperatorio", "usos", "activo")
    list_filter = ("categoria",)
    search_fields = ("nombre",)


@admin.register(OrdenExamenes)
class OrdenExamenesAdmin(AnulableAdmin):
    list_display = ("pk", "fecha", "paciente", "profesional", "anulado")
    search_fields = ("paciente__nombres", "paciente__apellidos")

    def has_change_permission(self, request, obj=None):
        return False
