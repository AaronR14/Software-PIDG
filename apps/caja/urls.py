from django.urls import path

from . import views

app_name = "caja"

urlpatterns = [
    path("", views.dia, name="dia"),
    path("liquidacion/", views.liquidacion, name="liquidacion"),
    path("porcentajes/", views.porcentajes, name="porcentajes"),
    path("tasa/", views.tasa, name="tasa"),
    path("cerrar/", views.cerrar, name="cerrar"),
    path("cierre/<int:pk>/reabrir/", views.reabrir, name="reabrir"),
    path("paciente/<int:pk>/", views.cuenta, name="cuenta"),
    path("paciente/<int:pk>/cobrar/", views.cobrar, name="cobrar"),
    path("pago/<int:pk>/", views.pago, name="pago"),
    path("pago/<int:pk>/recibo.pdf", views.recibo_pdf, name="recibo"),
    path("pago/<int:pk>/anular/", views.anular, name="anular"),
]
