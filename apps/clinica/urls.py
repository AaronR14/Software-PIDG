from django.urls import path

from . import views

app_name = "clinica"

urlpatterns = [
    path("paciente/<int:pk>/", views.ficha, name="ficha"),
]
