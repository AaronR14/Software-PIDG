from django.urls import path

from . import views

app_name = "laboratorio"

urlpatterns = [
    path("paciente/<int:pk>/", views.ordenes_paciente, name="ordenes_paciente"),
    path("paciente/<int:pk>/nueva/", views.orden_nueva, name="orden_nueva"),
    path("paciente/<int:pk>/<int:orden_id>/", views.orden_ver, name="orden"),
    path("paciente/<int:pk>/<int:orden_id>/orden.pdf", views.orden_pdf, name="orden_pdf"),
    path("paciente/<int:pk>/<int:orden_id>/anular/", views.orden_anular, name="orden_anular"),
    path("laboratorios/", views.laboratorios, name="laboratorios"),
    path("laboratorios/nuevo/", views.laboratorio_editar, name="laboratorio_nuevo"),
    path("laboratorios/<int:lab_id>/", views.laboratorio_editar, name="laboratorio_editar"),
]
