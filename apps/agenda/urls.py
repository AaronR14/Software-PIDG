from django.urls import path

from . import views

app_name = "agenda"

urlpatterns = [
    path("", views.semana, name="semana"),
    path("dia/", views.dia, name="dia"),
    path("nueva/", views.nueva, name="nueva"),
    path("<int:pk>/", views.editar, name="editar"),
    path("<int:pk>/estado/", views.cambiar_estado, name="estado"),
    path("google/", views.google, name="google"),
    path("correo/", views.correo_config, name="correo"),
    path("<int:pk>/recordatorio/", views.recordatorio, name="recordatorio"),
]
