from django.urls import path

from . import views

app_name = "gastos"

urlpatterns = [
    path("", views.lista, name="lista"),
    path("nuevo/", views.nuevo, name="nuevo"),
    path("categorias/", views.categorias, name="categorias"),
    path("<int:pk>/", views.detalle, name="detalle"),
    path("<int:pk>/comprobante/", views.comprobante, name="comprobante"),
    path("<int:pk>/anular/", views.anular, name="anular"),
]
