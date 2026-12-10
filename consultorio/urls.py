from django.contrib import admin
from django.urls import include, path

from django.views.generic import TemplateView

from apps.cuentas.views import ayuda, descargar_respaldo, inicio, respaldo

admin.site.site_header = "Administración del consultorio"
admin.site.site_title = "Consultorio"

urlpatterns = [
    path("", inicio, name="inicio"),
    path("cuentas/", include("django.contrib.auth.urls")),
    path("ayuda/", ayuda, name="ayuda"),
    path("respaldo/", respaldo, name="respaldo"),
    path("respaldo/descargar/", descargar_respaldo, name="descargar_respaldo"),
    path(
        "manifest.webmanifest",
        TemplateView.as_view(template_name="manifest.webmanifest", content_type="application/manifest+json"),
        name="manifest",
    ),
    path("pacientes/", include("apps.pacientes.urls")),
    path("agenda/", include("apps.agenda.urls")),
    path("clinica/", include("apps.clinica.urls")),
    path("caja/", include("apps.caja.urls")),
    path("firmas/", include("apps.firmas.urls")),
    path("recipes/", include("apps.recetas.urls")),
    path("tecnico/", include("apps.tecnico.urls")),
    path("examenes/", include("apps.examenes.urls")),
    path("controles/", include("apps.controles.urls")),
    path("inventario/", include("apps.inventario.urls")),
    path("gastos/", include("apps.gastos.urls")),
    path("avisos/", include("apps.avisos.urls")),
    path("admin/", admin.site.urls),
]
