from django.urls import path

from . import views

app_name = "controles"

urlpatterns = [
    path("", views.lista, name="lista"),
    path("nuevo/", views.nuevo, name="nuevo"),
    path("<int:pk>/", views.detalle, name="detalle"),
    path("<int:pk>/contacto/", views.contacto, name="contacto"),
    path("<int:pk>/descartar/", views.descartar, name="descartar"),
    path("<int:pk>/reabrir/", views.reabrir, name="reabrir"),
    path("<int:pk>/vincular/", views.vincular, name="vincular"),
]
