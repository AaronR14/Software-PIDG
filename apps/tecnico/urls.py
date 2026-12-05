from django.urls import path

from . import views

app_name = "tecnico"

urlpatterns = [
    path("paciente/<int:pk>/", views.ordenes_paciente, name="ordenes_paciente"),
    path("paciente/<int:pk>/nueva/", views.orden_nueva, name="orden_nueva"),
    path("paciente/<int:pk>/<int:orden_id>/", views.orden_ver, name="orden"),
    path("paciente/<int:pk>/<int:orden_id>/orden.pdf", views.orden_pdf, name="orden_pdf"),
    path("paciente/<int:pk>/<int:orden_id>/anular/", views.orden_anular, name="orden_anular"),
    path("tecnicos/", views.tecnicos, name="tecnicos"),
    path("tecnicos/nuevo/", views.tecnico_editar, name="tecnico_nuevo"),
    path("tecnicos/<int:lab_id>/", views.tecnico_editar, name="tecnico_editar"),
]
