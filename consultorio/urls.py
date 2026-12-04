from django.contrib import admin
from django.urls import include, path

from apps.cuentas.views import inicio

admin.site.site_header = "Administración del consultorio"
admin.site.site_title = "Consultorio"

urlpatterns = [
    path("", inicio, name="inicio"),
    path("cuentas/", include("django.contrib.auth.urls")),
    path("pacientes/", include("apps.pacientes.urls")),
    path("agenda/", include("apps.agenda.urls")),
    path("clinica/", include("apps.clinica.urls")),
    path("caja/", include("apps.caja.urls")),
    path("admin/", admin.site.urls),
]
