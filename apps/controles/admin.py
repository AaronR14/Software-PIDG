from django.contrib import admin

from .models import ContactoControl, Control


class ContactoInline(admin.TabularInline):
    model = ContactoControl
    extra = 0
    readonly_fields = ["creado_en", "creado_por"]


@admin.register(Control)
class ControlAdmin(admin.ModelAdmin):
    list_display = ["paciente", "motivo", "fecha", "estado", "profesional"]
    list_filter = ["estado", "profesional"]
    search_fields = ["paciente__nombres", "paciente__apellidos", "motivo"]
    raw_id_fields = ["paciente", "evolucion", "cita"]
    inlines = [ContactoInline]
