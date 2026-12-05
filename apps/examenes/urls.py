from django.urls import path

from . import views

app_name = "examenes"

urlpatterns = [
    path("paciente/<int:pk>/", views.ordenes, name="ordenes"),
    path("paciente/<int:pk>/nueva/", views.orden_nueva, name="orden_nueva"),
    path("paciente/<int:pk>/<int:orden_id>/", views.orden_ver, name="orden"),
    path("paciente/<int:pk>/<int:orden_id>/orden.pdf", views.orden_pdf, name="orden_pdf"),
    path("paciente/<int:pk>/<int:orden_id>/anular/", views.orden_anular, name="orden_anular"),
    path("lista/", views.lista_examenes, name="lista"),
    path("lista/nuevo/", views.examen_editar, name="examen_nuevo"),
    path("lista/<int:examen_id>/", views.examen_editar, name="examen_editar"),
]
