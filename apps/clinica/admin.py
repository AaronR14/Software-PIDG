from django.contrib import admin

from apps.cuentas.admin_utils import CAMPOS_ANULACION, AnulableAdmin, AuditadoAdmin

from .models import (
    Anexo, Antecedentes, Archivo, Evolucion, ExamenClinico, ItemPlan, MaterialCasaDental, PlanTratamiento, Prestacion,
    RegistroOdontograma,
)


@admin.register(Prestacion)
class PrestacionAdmin(AuditadoAdmin):
    list_display = ("codigo", "nombre", "categoria", "precio", "por_diente", "hallazgo_odontograma", "activo")
    list_display_links = ("codigo", "nombre")
    list_editable = ("precio", "activo")
    list_filter = ("categoria", "activo")
    search_fields = ("nombre", "codigo")
    ordering = ("categoria", "nombre")


class ItemPlanInline(admin.TabularInline):
    model = ItemPlan
    extra = 0
    fields = ("fase", "prestacion", "diente", "caras", "cantidad", "precio_unitario", "descuento", "estado", "anulado")
    readonly_fields = ("anulado",)
    can_delete = False


@admin.register(PlanTratamiento)
class PlanAdmin(AuditadoAdmin):
    list_display = ("nombre", "paciente", "tipo", "estado", "creado_en")
    list_filter = ("tipo", "estado")
    search_fields = ("paciente__nombres", "paciente__apellidos", "nombre")
    autocomplete_fields = ("paciente",)
    inlines = [ItemPlanInline]

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(MaterialCasaDental)
class MaterialCasaDentalAdmin(AnulableAdmin):
    list_display = ("fecha", "descripcion", "casa_dental", "monto", "odontologo", "item", "anulado")
    list_filter = ("anulado", "odontologo")
    date_hierarchy = "fecha"
    search_fields = ("descripcion", "casa_dental", "item__plan__paciente__nombres", "item__plan__paciente__apellidos")
    raw_id_fields = ("item",)
    readonly_fields = CAMPOS_ANULACION + ("porcentaje_clinica",)


@admin.register(Evolucion)
class EvolucionAdmin(AnulableAdmin):
    list_display = ("fecha", "paciente", "profesional", "anulado")
    list_filter = ("anulado",)
    autocomplete_fields = ("paciente",)


@admin.register(RegistroOdontograma)
class RegistroOdontogramaAdmin(AnulableAdmin):
    list_display = ("paciente", "diente", "caras", "hallazgo", "tipo", "anulado")
    list_filter = ("tipo", "anulado")
    autocomplete_fields = ("paciente",)


@admin.register(Archivo)
class ArchivoAdmin(AnulableAdmin):
    list_display = ("paciente", "tipo", "descripcion", "creado_en", "anulado")
    list_filter = ("tipo", "anulado")
    autocomplete_fields = ("paciente",)


@admin.register(Antecedentes)
class AntecedentesAdmin(admin.ModelAdmin):
    """Solo lectura: los antecedentes se cargan desde la ficha y cada cambio es una versión nueva."""

    list_display = ("paciente", "creado_en", "creado_por")
    search_fields = ("paciente__nombres", "paciente__apellidos")
    readonly_fields = ("paciente", "datos", "creado_en", "creado_por")

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(ExamenClinico)
class ExamenClinicoAdmin(AnulableAdmin):
    list_display = ("fecha", "paciente", "profesional", "anulado")
    list_filter = ("anulado",)
    autocomplete_fields = ("paciente",)


@admin.register(Anexo)
class AnexoAdmin(AnulableAdmin):
    list_display = ("__str__", "paciente", "profesional", "creado_en", "anulado")
    list_filter = ("tipo", "anulado")
    search_fields = ("paciente__nombres", "paciente__apellidos", "paciente__cedula")
