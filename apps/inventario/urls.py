from django.urls import path

from . import views

app_name = "inventario"

urlpatterns = [
    path("", views.lista, name="lista"),
    path("comprar/", views.comprar, name="comprar"),
    path("nuevo/", views.material_nuevo, name="nuevo"),
    path("<int:pk>/", views.material, name="material"),
    path("<int:pk>/editar/", views.material_editar, name="editar"),
    path("<int:pk>/usar/", views.salida_rapida, name="salida_rapida"),
    path("<int:pk>/<str:tipo>/", views.movimiento_nuevo, name="movimiento"),
    path("movimiento/<int:pk>/anular/", views.movimiento_anular, name="anular"),
]
