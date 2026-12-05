from django.contrib import admin

from apps.cuentas.admin_utils import AnulableAdmin, AuditadoAdmin

from .models import ItemRecipe, Medicamento, PlantillaIndicaciones, Recipe


@admin.register(Medicamento)
class MedicamentoAdmin(AuditadoAdmin):
    list_display = ("nombre", "presentacion", "cantidad", "indicacion", "usos", "activo")
    search_fields = ("nombre",)


@admin.register(PlantillaIndicaciones)
class PlantillaIndicacionesAdmin(AuditadoAdmin):
    list_display = ("nombre", "activo", "actualizado_en")


class ItemInline(admin.TabularInline):
    model = ItemRecipe
    extra = 0
    can_delete = False

    def has_add_permission(self, request, obj=None):
        return False

    def has_change_permission(self, request, obj=None):
        return False


@admin.register(Recipe)
class RecipeAdmin(AnulableAdmin):
    list_display = ("pk", "fecha", "paciente", "profesional", "anulado")
    search_fields = ("paciente__nombres", "paciente__apellidos")
    inlines = [ItemInline]

    def has_change_permission(self, request, obj=None):
        return False
