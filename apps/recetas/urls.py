from django.urls import path

from . import views

app_name = "recetas"

urlpatterns = [
    path("paciente/<int:pk>/", views.recipes, name="recipes"),
    path("paciente/<int:pk>/nuevo/", views.recipe_nuevo, name="recipe_nuevo"),
    path("paciente/<int:pk>/<int:recipe_id>/", views.recipe_ver, name="recipe"),
    path("paciente/<int:pk>/<int:recipe_id>/<str:formato>.pdf", views.recipe_pdf, name="pdf"),
    path("paciente/<int:pk>/<int:recipe_id>/anular/", views.recipe_anular, name="anular"),
    path("medicamentos/", views.medicamentos, name="medicamentos"),
    path("medicamentos/nuevo/", views.medicamento_editar, name="medicamento_nuevo"),
    path("medicamentos/<int:medicamento_id>/", views.medicamento_editar, name="medicamento_editar"),
    path("indicaciones/nueva/", views.plantilla_editar, name="plantilla_nueva"),
    path("indicaciones/<int:plantilla_id>/", views.plantilla_editar, name="plantilla_editar"),
    path("mis-datos/", views.mis_datos, name="mis_datos"),
    path("mis-datos/firma.png", views.mi_firma, name="mi_firma"),
]
