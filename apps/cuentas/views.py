import logging

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.http import HttpResponse
from django.shortcuts import render
from django.views.decorators.http import require_POST

from .respaldo import nombre_respaldo, volcar_json

log = logging.getLogger(__name__)


@login_required
def inicio(request):
    return render(request, "inicio.html")


@login_required
def respaldo(request):
    """Página para descargar un respaldo completo de los datos (solo administradores)."""
    if not request.user.is_superuser:
        raise PermissionDenied
    return render(request, "cuentas/respaldo.html")


@require_POST
@login_required
def descargar_respaldo(request):
    if not request.user.is_superuser:
        raise PermissionDenied
    respuesta = HttpResponse(content_type="application/gzip")
    respuesta["Content-Disposition"] = f'attachment; filename="{nombre_respaldo()}"'
    volcar_json(respuesta)
    log.warning("Respaldo descargado por %s desde %s", request.user, request.META.get("REMOTE_ADDR"))
    return respuesta
