from django.contrib import admin

from apps.cuentas.admin_utils import CAMPOS_ANULACION, AnulableAdmin

from .models import AplicacionPago, CierreCaja, Pago


class AplicacionInline(admin.TabularInline):
    model = AplicacionPago
    fk_name = "pago"
    extra = 0
    fields = ("item", "monto", "junto_con", "creado_en", "creado_por")
    readonly_fields = fields
    can_delete = False

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(Pago)
class PagoAdmin(AnulableAdmin):
    list_display = ("fecha", "paciente", "monto", "medio", "monto_bs", "odontologo", "anulado")
    list_filter = ("medio", "anulado", "odontologo")
    date_hierarchy = "fecha"
    search_fields = ("paciente__nombres", "paciente__apellidos", "referencia")
    autocomplete_fields = ("paciente",)
    inlines = [AplicacionInline]

    def save_model(self, request, obj, form, change):
        if change and "odontologo" in form.changed_data:
            obj.porcentaje_clinica = obj.odontologo.porcentaje_clinica if obj.odontologo_id else None
        super().save_model(request, obj, form, change)


@admin.register(CierreCaja)
class CierreCajaAdmin(AnulableAdmin):
    list_display = ("fecha", "efectivo_usd_contado", "efectivo_bs_contado", "creado_por", "anulado")
    list_filter = ("anulado",)
    date_hierarchy = "fecha"
    readonly_fields = (*CAMPOS_ANULACION, "resumen")
