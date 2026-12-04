from django.urls import path

from . import views

app_name = "clinica"

urlpatterns = [
    path("paciente/<int:pk>/", views.ficha, name="ficha"),
    path("paciente/<int:pk>/antecedentes/", views.antecedentes, name="antecedentes"),
    path("paciente/<int:pk>/antecedentes/historial/", views.antecedentes_historial, name="antecedentes_historial"),
    path("paciente/<int:pk>/examen/", views.examenes, name="examenes"),
    path("paciente/<int:pk>/examen/nuevo/", views.examen_nuevo, name="examen_nuevo"),
    path("paciente/<int:pk>/examen/<int:examen_id>/anular/", views.examen_anular, name="examen_anular"),
    path("paciente/<int:pk>/odontograma/", views.ver_odontograma, name="odontograma"),
    path("paciente/<int:pk>/odontograma/<int:registro_id>/anular/", views.odontograma_anular,
         name="odontograma_anular"),
    path("paciente/<int:pk>/evoluciones/", views.evoluciones, name="evoluciones"),
    path("paciente/<int:pk>/evoluciones/<int:evolucion_id>/anular/", views.evolucion_anular,
         name="evolucion_anular"),
    path("paciente/<int:pk>/archivos/", views.archivos, name="archivos"),
    path("paciente/<int:pk>/archivos/<int:archivo_id>/", views.archivo_ver, name="archivo_ver"),
    path("paciente/<int:pk>/archivos/<int:archivo_id>/anular/", views.archivo_anular, name="archivo_anular"),
]
