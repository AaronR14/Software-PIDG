from django.urls import path

from . import views

app_name = "caja"

urlpatterns = [
    path("", views.dia, name="dia"),
]
