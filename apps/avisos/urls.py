from django.urls import path

from . import views

app_name = "avisos"
urlpatterns = [
    path("controles/ocultar/", views.ocultar_controles, name="ocultar_controles"),
]
