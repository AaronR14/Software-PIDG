from django.contrib import admin

from apps.cuentas.admin_utils import CAMPOS_ANULACION, AnulableAdmin, AuditadoAdmin

from .models import Consentimiento, Firma, PlantillaConsentimiento


@admin.register(PlantillaConsentimiento)
class PlantillaAdmin(AuditadoAdmin):
    list_display = ("nombre", "activo", "actualizado_en")


@admin.register(Consentimiento)
class ConsentimientoAdmin(AnulableAdmin):
    list_display = ("titulo", "paciente", "profesional", "fecha", "anulado")
    search_fields = ("paciente__nombres", "paciente__apellidos", "titulo")

    def has_change_permission(self, request, obj=None):
        return False


@admin.register(Firma)
class FirmaAdmin(AnulableAdmin):
    """Solo lectura: una firma no se modifica ni desde la administración."""

    list_display = ("firmante", "paciente", "tipo", "firmado_en", "medio", "recogida_por", "anulado")
    list_filter = ("tipo", "medio", "anulado")
    exclude = ("imagen",)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False
