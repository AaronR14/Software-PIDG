from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import Usuario


@admin.register(Usuario)
class UsuarioAdmin(UserAdmin):
    list_display = ("username", "first_name", "last_name", "rol", "porcentaje_clinica", "is_active")
    list_filter = ("rol", "is_active")
    fieldsets = UserAdmin.fieldsets + (("Consultorio", {"fields": ("rol", "porcentaje_clinica")}),
                                          ("Datos para récipes", {"fields": ("prefijo", "especialidad",
                                                                             "cedula_identidad", "cov", "mpps")}),
                                          ("Calendario del teléfono", {"fields": ("correo_calendario",
                                                                                  "calendario_activo")}))
    add_fieldsets = UserAdmin.add_fieldsets + (("Consultorio", {"fields": ("rol", "first_name", "last_name")}),)


from .models import RegistroAcceso  # noqa: E402


@admin.register(RegistroAcceso)
class RegistroAccesoAdmin(admin.ModelAdmin):
    list_display = ("fecha", "usuario", "paciente", "vista", "ip")
    list_filter = ("vista", "usuario")
    date_hierarchy = "fecha"

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
