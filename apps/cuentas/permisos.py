"""Control de acceso por rol para vistas."""

from functools import wraps

from django.contrib.auth.decorators import login_required
from django.contrib.auth.mixins import LoginRequiredMixin
from django.core.exceptions import PermissionDenied

from .models import Rol


def rol_requerido(*roles):
    """Decorador: exige sesión iniciada y uno de los roles indicados."""

    def decorador(vista):
        @login_required
        @wraps(vista)
        def envuelta(request, *args, **kwargs):
            if request.user.is_superuser or request.user.rol in roles:
                return vista(request, *args, **kwargs)
            raise PermissionDenied
        return envuelta

    return decorador


solo_odontologo = rol_requerido(Rol.ODONTOLOGO)
cualquier_rol = rol_requerido(Rol.ODONTOLOGO, Rol.RECEPCION)


def solo_administrador(vista):
    """Decorador: solo el administrador del sistema (superusuario)."""

    @login_required
    @wraps(vista)
    def envuelta(request, *args, **kwargs):
        if request.user.is_superuser:
            return vista(request, *args, **kwargs)
        raise PermissionDenied
    return envuelta


class RolRequeridoMixin(LoginRequiredMixin):
    """Versión para vistas basadas en clases: define `roles = [...]`."""

    roles = (Rol.ODONTOLOGO, Rol.RECEPCION)

    def dispatch(self, request, *args, **kwargs):
        if not request.user.is_authenticated:
            return self.handle_no_permission()
        if not (request.user.is_superuser or request.user.rol in self.roles):
            raise PermissionDenied
        return super().dispatch(request, *args, **kwargs)
