from django.contrib import admin

CAMPOS_ANULACION = ("anulado", "motivo_anulacion", "anulado_por", "anulado_en", "creado_por", "creado_en")


class AnulableAdmin(admin.ModelAdmin):
    """Admin para registros que no se borran: sin botón de borrar y con la anulación a la vista."""

    readonly_fields = CAMPOS_ANULACION

    def has_delete_permission(self, request, obj=None):
        return False

    def save_model(self, request, obj, form, change):
        if not change and obj.creado_por_id is None:
            obj.creado_por = request.user
        super().save_model(request, obj, form, change)


class AuditadoAdmin(admin.ModelAdmin):
    readonly_fields = ("creado_por", "creado_en")

    def save_model(self, request, obj, form, change):
        if not change and obj.creado_por_id is None:
            obj.creado_por = request.user
        super().save_model(request, obj, form, change)
