"""Lista de hallazgos del odontograma: la editan los odontólogos."""

from django.contrib import messages
from django.db.models import Count
from django.shortcuts import get_object_or_404, redirect, render

from apps.cuentas.permisos import solo_odontologo

from .forms import HallazgoForm
from .models import HallazgoOdontograma, Prestacion, RegistroOdontograma


@solo_odontologo
def hallazgos(request):
    ver_inactivos = request.GET.get("inactivos") == "1"
    lista = HallazgoOdontograma.objects.all() if ver_inactivos else HallazgoOdontograma.objects.filter(activo=True)
    usos = dict(RegistroOdontograma.objects.filter(anulado=False).order_by().values_list("hallazgo")
                .annotate(n=Count("id")).values_list("hallazgo", "n"))
    filas = [(h, usos.get(h.nombre, 0)) for h in lista]
    return render(request, "clinica/hallazgos.html", {
        "filas": filas,
        "ver_inactivos": ver_inactivos,
        "n_inactivos": HallazgoOdontograma.objects.filter(activo=False).count(),
        "zona": "precios",
    })


@solo_odontologo
def hallazgo_editar(request, hallazgo_id=None):
    hallazgo = get_object_or_404(HallazgoOdontograma, pk=hallazgo_id) if hallazgo_id else None
    form = HallazgoForm(request.POST or None, instance=hallazgo)
    if request.method == "POST" and form.is_valid():
        nuevo = form.save(commit=False)
        if not nuevo.pk:
            nuevo.creado_por = request.user
        nuevo.save()
        messages.success(request, f"Hallazgo «{nuevo.nombre}» guardado.")
        return redirect("clinica:hallazgos")
    return render(request, "clinica/hallazgo_form.html", {
        "form": form, "hallazgo": hallazgo, "zona": "precios",
        "en_prestaciones": Prestacion.objects.filter(hallazgo_odontograma=hallazgo.nombre) if hallazgo else [],
    })
