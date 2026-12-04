from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import LoginView
from django.shortcuts import redirect, render

from .forms import PrimerUsuarioForm
from .models import Rol, Usuario


@login_required
def inicio(request):
    return render(request, "inicio.html")


class EntrarView(LoginView):
    """Login. Si todavía no hay usuarios, lleva a crear el primero."""

    def dispatch(self, request, *args, **kwargs):
        if not Usuario.objects.exists():
            return redirect("primer_uso")
        return super().dispatch(request, *args, **kwargs)


def primer_uso(request):
    """Crea el primer usuario (odontólogo administrador). Solo funciona con la base vacía."""
    if Usuario.objects.exists():
        return redirect("login")
    form = PrimerUsuarioForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        usuario = form.save(commit=False)
        usuario.rol = Rol.ODONTOLOGO
        usuario.is_staff = True
        usuario.is_superuser = True
        usuario.save()
        login(request, usuario)
        return redirect("inicio")
    return render(request, "registration/primer_uso.html", {"form": form})
