"""Anexos por especialidad: se agregan a una evolución y se ven en la pestaña Anexos.

Solo odontólogos. No se editan: se anulan con motivo y se crea uno nuevo, que
parte de lo anotado en el anexo anterior del mismo tipo (y del mismo diente).
"""

from django.contrib import messages
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from apps.cuentas.permisos import solo_odontologo
from apps.pacientes.models import Paciente

from . import campos_anexos, fdi, periodontograma
from .forms_anexos import AnexoForm
from .models import Anexo, Evolucion
from .views import _anular, _contexto


def _config(tipo):
    try:
        return campos_anexos.tipo(tipo)
    except KeyError:
        raise Http404("Tipo de anexo desconocido.")


def _anterior(paciente, config, diente):
    qs = paciente.anexos.vigentes().filter(tipo=config.clave)
    if config.diente == "obligatorio":
        if not diente:
            return None
        qs = qs.filter(diente=diente)
    return qs.first()


def _inicial(paciente, config, anterior):
    """Datos con los que arranca el formulario."""
    if config.periodontograma:
        if anterior:
            perio = periodontograma.solo_estados(anterior.periodontograma)
        else:
            perio = periodontograma.desde_odontograma(paciente.odontograma.vigentes())
        return {"periodontograma": perio}
    if not anterior:
        return {}
    return {k: v for k, v in anterior.datos.items() if k not in config.copiar_excepto}


def _diente_sugerido(evolucion):
    """Si en la sesión se marcó un solo diente del plan, se propone ese."""
    dientes = {i.diente for i in evolucion.items_realizados.all() if i.diente}
    return dientes.pop() if len(dientes) == 1 else None


@solo_odontologo
def anexos(request, pk):
    paciente = get_object_or_404(Paciente, pk=pk)
    especialidad = request.GET.get("especialidad", "")
    lista = paciente.anexos.select_related("profesional", "evolucion", "anulado_por")
    if especialidad:
        lista = lista.filter(tipo__in=[t.clave for t in campos_anexos.TIPOS if t.especialidad == especialidad])
    ultima = paciente.evoluciones.vigentes().first()
    return render(request, "clinica/anexos.html", _contexto(
        request, paciente, "anexos", "anexos", anexos=lista, especialidad=especialidad,
        especialidades=campos_anexos.ESPECIALIDADES, tipos=campos_anexos.TIPOS, ultima=ultima,
    ))


@solo_odontologo
def anexo_nuevo(request, pk, evolucion_id, tipo):
    paciente = get_object_or_404(Paciente, pk=pk)
    evolucion = get_object_or_404(Evolucion, pk=evolucion_id, paciente=paciente)
    if evolucion.anulado:
        messages.error(request, "Esa evolución está anulada: agrega el anexo a una sesión vigente.")
        return redirect("clinica:evoluciones", paciente.pk)
    config = _config(tipo)
    diente = request.GET.get("diente")
    diente = int(diente) if diente and diente.isdigit() else _diente_sugerido(evolucion)
    anterior = _anterior(paciente, config, diente)
    form = AnexoForm(
        request.POST or None, config=config, inicial=_inicial(paciente, config, anterior),
        dientes=fdi.dientes_de(paciente.denticion_efectiva), diente_inicial=diente,
    )
    if request.method == "POST" and form.is_valid():
        anexo = Anexo.objects.create(
            paciente=paciente, evolucion=evolucion, profesional=request.user, creado_por=request.user,
            tipo=config.clave, diente=form.cleaned_data.get("diente"), datos=form.datos(),
        )
        messages.success(request, f"Anexo «{anexo.titulo}» guardado.")
        return redirect("clinica:anexo", paciente.pk, anexo.pk)
    return render(request, "clinica/anexo_form.html", _contexto(
        request, paciente, "anexos", f"anexo {config.nombre}", form=form, config=config, evolucion=evolucion,
        anterior=anterior if not config.periodontograma else None,
        columnas=campos_anexos.COLUMNAS_CONDUCTO, metodos=campos_anexos.METODOS_LONGITUD,
        nombres_conducto=campos_anexos.NOMBRES_CONDUCTO,
    ))


@solo_odontologo
def anexo_ver(request, pk, anexo_id):
    anexo = get_object_or_404(Anexo.objects.select_related("evolucion", "profesional"), pk=anexo_id, paciente_id=pk)
    ctx = _contexto(request, anexo.paciente, "anexos", f"anexo {anexo.pk}", anexo=anexo, config=anexo.config,
                    columnas=campos_anexos.COLUMNAS_CONDUCTO)
    if anexo.config.periodontograma:
        ctx["resumen"] = periodontograma.resumen(anexo.periodontograma)
        previo = (anexo.paciente.anexos.vigentes().filter(tipo=anexo.tipo, creado_en__lt=anexo.creado_en)
                  .exclude(pk=anexo.pk).first())
        if previo and periodontograma.tiene_medidas(previo.periodontograma):
            ctx["previo"] = previo
            ctx["resumen_previo"] = periodontograma.resumen(previo.periodontograma)
    return render(request, "clinica/anexo.html", ctx)


@solo_odontologo
@require_POST
def anexo_anular(request, pk, anexo_id):
    anexo = get_object_or_404(Anexo, pk=anexo_id, paciente_id=pk)
    return _anular(request, anexo, reverse("clinica:anexo", args=[pk, anexo.pk]))
