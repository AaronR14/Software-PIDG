"""Anexos por especialidad: se llenan desde la ficha (pestaña Anexos).

Solo odontólogos. No se editan: para actualizar uno se crea una versión nueva,
que parte de lo anotado en la anterior del mismo tipo (y del mismo diente); la
vieja queda en el historial. Un error se anula con motivo. En la evolución solo
se corrobora que los anexos vigentes siguen al día (ver `views.evoluciones`).
"""

from django.contrib import messages
from django.db.models import Q
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from apps.cuentas.permisos import solo_odontologo
from apps.pacientes.models import Paciente

from . import campos_anexos, fdi, periodontograma
from .forms_anexos import AnexoForm
from .models import Anexo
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


@solo_odontologo
def anexos(request, pk):
    paciente = get_object_or_404(Paciente, pk=pk)
    especialidad = request.GET.get("especialidad", "")
    lista = paciente.anexos.select_related("profesional", "anulado_por")
    if especialidad:
        lista = lista.filter(tipo__in=[t.clave for t in campos_anexos.TIPOS if t.especialidad == especialidad])
    vigentes = {a.pk for a in Anexo.vigentes_de(paciente)}
    return render(request, "clinica/anexos.html", _contexto(
        request, paciente, "anexos", "anexos", anexos=lista, especialidad=especialidad, vigentes=vigentes,
        especialidades=campos_anexos.ESPECIALIDADES, tipos=campos_anexos.TIPOS,
    ))


def _volver(request, paciente, anexo):
    if request.GET.get("volver") == "evoluciones":
        return redirect(reverse("clinica:evoluciones", args=[paciente.pk]) + "#anexos-ficha")
    return redirect("clinica:anexo", paciente.pk, anexo.pk)


@solo_odontologo
def anexo_nuevo(request, pk, tipo):
    paciente = get_object_or_404(Paciente, pk=pk)
    config = _config(tipo)
    diente = request.GET.get("diente")
    diente = int(diente) if diente and diente.isdigit() else None
    anterior = _anterior(paciente, config, diente)
    form = AnexoForm(
        request.POST or None, config=config, inicial=_inicial(paciente, config, anterior),
        dientes=fdi.dientes_de(paciente.denticion_efectiva), diente_inicial=diente,
    )
    if request.method == "POST" and form.is_valid():
        anexo = Anexo.objects.create(
            paciente=paciente, profesional=request.user, creado_por=request.user, tipo=config.clave,
            fecha=form.cleaned_data["fecha"], diente=form.cleaned_data.get("diente"), datos=form.datos(),
        )
        messages.success(request, f"Anexo «{anexo.titulo}» guardado."
                         + (" La versión anterior queda en el historial." if anterior else ""))
        return _volver(request, paciente, anexo)
    return render(request, "clinica/anexo_form.html", _contexto(
        request, paciente, "anexos", f"anexo {config.nombre}", form=form, config=config,
        anterior=anterior, volver=request.GET.get("volver", ""),
        columnas=campos_anexos.COLUMNAS_CONDUCTO, metodos=campos_anexos.METODOS_LONGITUD,
        nombres_conducto=campos_anexos.NOMBRES_CONDUCTO,
    ))


@solo_odontologo
def anexo_ver(request, pk, anexo_id):
    anexo = get_object_or_404(Anexo.objects.select_related("profesional"), pk=anexo_id, paciente_id=pk)
    historial = (anexo.paciente.anexos.filter(tipo=anexo.tipo, diente=anexo.diente)
                 .select_related("profesional").exclude(pk=anexo.pk))
    revisiones = anexo.revisado_en.vigentes().select_related("profesional").order_by("-fecha")
    ctx = _contexto(request, anexo.paciente, "anexos", f"anexo {anexo.pk}", anexo=anexo, config=anexo.config,
                    columnas=campos_anexos.COLUMNAS_CONDUCTO, historial=historial, revisiones=revisiones)
    if anexo.config.periodontograma:
        ctx["resumen"] = periodontograma.resumen(anexo.periodontograma)
        previo = (anexo.paciente.anexos.vigentes().filter(tipo=anexo.tipo)
                  .filter(Q(fecha__lt=anexo.fecha) | Q(fecha=anexo.fecha, creado_en__lt=anexo.creado_en))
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
