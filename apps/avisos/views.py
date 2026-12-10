from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect
from django.utils import timezone
from django.views.decorators.http import require_POST

from .context_processors import CLAVE


@require_POST
@login_required
def ocultar_controles(request):
    """«Ocultar hasta mañana»: el aviso vuelve a salir al día siguiente."""
    request.session[CLAVE] = timezone.localdate().isoformat()
    siguiente = request.POST.get("siguiente", "")
    return redirect(siguiente if siguiente.startswith("/") and not siguiente.startswith("//") else "inicio")
