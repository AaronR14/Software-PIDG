from django.urls import path

from . import views, views_anexos, views_hallazgos, views_planes

app_name = "clinica"

urlpatterns = [
    path("paciente/<int:pk>/", views.ficha, name="ficha"),
    path("paciente/<int:pk>/antecedentes/", views.antecedentes, name="antecedentes"),
    path("paciente/<int:pk>/antecedentes/historial/", views.antecedentes_historial, name="antecedentes_historial"),
    path("paciente/<int:pk>/examen/", views.examenes, name="examenes"),
    path("paciente/<int:pk>/examen/nuevo/", views.examen_nuevo, name="examen_nuevo"),
    path("paciente/<int:pk>/examen/<int:examen_id>/anular/", views.examen_anular, name="examen_anular"),
    path("paciente/<int:pk>/odontograma/", views.ver_odontograma, name="odontograma"),
    path("paciente/<int:pk>/odontograma/denticion/", views.odontograma_denticion, name="odontograma_denticion"),
    path("paciente/<int:pk>/odontograma/<int:registro_id>/anular/", views.odontograma_anular,
         name="odontograma_anular"),
    path("paciente/<int:pk>/evoluciones/", views.evoluciones, name="evoluciones"),
    path("paciente/<int:pk>/evoluciones/<int:evolucion_id>/anular/", views.evolucion_anular,
         name="evolucion_anular"),
    path("paciente/<int:pk>/anexos/", views_anexos.anexos, name="anexos"),
    path("paciente/<int:pk>/anexos/<int:anexo_id>/", views_anexos.anexo_ver, name="anexo"),
    path("paciente/<int:pk>/anexos/<int:anexo_id>/anular/", views_anexos.anexo_anular, name="anexo_anular"),
    path("paciente/<int:pk>/anexos/nuevo/<str:tipo>/", views_anexos.anexo_nuevo, name="anexo_nuevo"),
    path("paciente/<int:pk>/archivos/", views.archivos, name="archivos"),
    path("paciente/<int:pk>/archivos/<int:archivo_id>/", views.archivo_ver, name="archivo_ver"),
    path("paciente/<int:pk>/archivos/<int:archivo_id>/anular/", views.archivo_anular, name="archivo_anular"),
    path("paciente/<int:pk>/planes/", views_planes.planes, name="planes"),
    path("paciente/<int:pk>/planes/<int:plan_id>/", views_planes.plan_detalle, name="plan"),
    path("paciente/<int:pk>/planes/<int:plan_id>/editar/", views_planes.plan_editar, name="plan_editar"),
    path("paciente/<int:pk>/planes/<int:plan_id>/estado/", views_planes.plan_estado, name="plan_estado"),
    path("paciente/<int:pk>/planes/<int:plan_id>/descuento/", views_planes.plan_descuento, name="plan_descuento"),
    path("paciente/<int:pk>/planes/<int:plan_id>/items/<int:item_id>/anular/", views_planes.item_anular,
         name="item_anular"),
    path("paciente/<int:pk>/planes/<int:plan_id>/presupuesto/<str:formato>.pdf", views_planes.presupuesto_pdf,
         name="presupuesto"),
    path("hallazgos/", views_hallazgos.hallazgos, name="hallazgos"),
    path("hallazgos/nuevo/", views_hallazgos.hallazgo_editar, name="hallazgo_nuevo"),
    path("hallazgos/<int:hallazgo_id>/", views_hallazgos.hallazgo_editar, name="hallazgo_editar"),
    path("prestaciones/", views_planes.prestaciones, name="prestaciones"),
    path("prestaciones/precios/", views_planes.prestaciones_precios, name="prestaciones_precios"),
    path("prestaciones/nueva/", views_planes.prestacion_editar, name="prestacion_nueva"),
    path("prestaciones/<int:prestacion_id>/", views_planes.prestacion_editar, name="prestacion_editar"),
]
