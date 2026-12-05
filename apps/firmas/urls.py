from django.urls import path

from . import views

app_name = "firmas"

urlpatterns = [
    path("plantillas/", views.plantillas, name="plantillas"),
    path("plantillas/nueva/", views.plantilla_editar, name="plantilla_nueva"),
    path("plantillas/<int:plantilla_id>/", views.plantilla_editar, name="plantilla_editar"),
    path("paciente/<int:pk>/consentimientos/", views.consentimientos, name="consentimientos"),
    path("paciente/<int:pk>/consentimientos/<int:consentimiento_id>/", views.consentimiento, name="consentimiento"),
    path("paciente/<int:pk>/consentimientos/<int:consentimiento_id>/anular/", views.consentimiento_anular,
         name="consentimiento_anular"),
    path("paciente/<int:pk>/<str:tipo>/<int:objeto_id>/firmar/", views.firmar, name="firmar"),
    path("paciente/<int:pk>/<str:tipo>/<int:objeto_id>/telefono/", views.solicitar, name="solicitar"),
    path("paciente/<int:pk>/<str:tipo>/<int:objeto_id>/documento.pdf", views.documento_pdf, name="pdf"),
    path("solicitud/<int:solicitud_id>/estado/", views.solicitud_estado, name="solicitud_estado"),
    path("solicitud/<int:solicitud_id>/cancelar/", views.solicitud_cancelar, name="solicitud_cancelar"),
    path("firma/<int:firma_id>/", views.firma_ver, name="firma"),
    path("firma/<int:firma_id>/firma.png", views.firma_imagen, name="firma_imagen"),
    path("firma/<int:firma_id>/anular/", views.firma_anular, name="firma_anular"),
    path("f/<str:token>/", views.telefono, name="telefono"),
]
