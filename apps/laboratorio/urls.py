from django.urls import path

from . import views

app_name = "laboratorio"

urlpatterns = [
    path("", views.lista, name="lista"),
    path("paciente/<int:pk>/", views.ordenes_paciente, name="ordenes_paciente"),
    path("paciente/<int:pk>/nueva/", views.orden_nueva, name="orden_nueva"),
    path("orden/<int:orden_id>/", views.orden_ver, name="orden"),
    path("orden/<int:orden_id>/editar/", views.orden_editar, name="orden_editar"),
    path("orden/<int:orden_id>/estado/", views.orden_estado, name="orden_estado"),
    path("orden/<int:orden_id>/costo/", views.orden_costo, name="orden_costo"),
    path("orden/<int:orden_id>/anular/", views.orden_anular, name="orden_anular"),
    path("orden/<int:orden_id>/orden.pdf", views.orden_pdf, name="orden_pdf"),
    path("laboratorios/", views.laboratorios, name="laboratorios"),
    path("laboratorios/nuevo/", views.laboratorio_editar, name="laboratorio_nuevo"),
    path("laboratorios/<int:lab_id>/", views.laboratorio_editar, name="laboratorio_editar"),
]
