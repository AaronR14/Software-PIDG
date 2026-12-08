"""Ficha clínica: resumen, antecedentes, examen, odontograma, evoluciones y archivos.

Todo aquí es solo para odontólogos (`solo_odontologo`): recepción recibe 403.
Cada apertura de una pestaña queda en el registro de accesos. Nada se borra:
evoluciones, exámenes, marcas del odontograma y archivos se anulan con motivo,
y los antecedentes guardan una versión nueva en cada cambio.
"""

import mimetypes
from urllib.parse import urlencode
from datetime import date

from django.contrib import messages
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Q
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.template.loader import render_to_string
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from apps.agenda.forms import ProximaCitaForm, resumen_pendientes
from apps.agenda import calendario_odontologo, correo
from apps.agenda.models import EstadoCita

from apps.controles import intervalos, servicios as controles
from apps.controles.forms import ControlEnEvolucionForm
from apps.controles.models import Control
from apps.cuentas.models import registrar_acceso
from apps.cuentas.permisos import solo_odontologo
from apps.pacientes.models import EDAD_MIXTA_DESDE, EDAD_PERMANENTE_DESDE, Denticion, Paciente

from . import campos_ficha, odontograma
from . import dientes as anat
from .forms import items_pendientes
from .forms import (
    AnularForm, ArchivoForm, EvolucionForm, ExamenFechaForm, FichaDinamicaForm, RegistroOdontogramaForm,
)
from .models import Antecedentes, Archivo, Evolucion, ExamenClinico, RegistroOdontograma, TipoRegistro
from apps.cuentas.formato import fecha_hora


def _contexto(request, paciente, pestana, vista_acceso=None, **extra):
    """Contexto común de todas las pestañas (encabezado, alerta médica, navegación)."""
    if vista_acceso and request.method == "GET":
        registrar_acceso(request, paciente, vista_acceso)
    antecedentes = Antecedentes.vigentes_de(paciente)
    return {
        "paciente": paciente,
        "pestana": pestana,
        "antecedentes": antecedentes,
        "alertas": antecedentes.alertas() if antecedentes else [],
        **extra,
    }


def _anular(request, obj, destino):
    form = AnularForm(request.POST)
    if form.is_valid():
        try:
            obj.anular(request.user, form.cleaned_data["motivo"])
            messages.success(request, "Registro anulado. Sigue visible en el historial.")
        except ValidationError as e:
            messages.error(request, " ".join(e.messages))
    else:
        messages.error(request, "Indica el motivo de la anulación.")
    return redirect(destino)


# ----------------------------------------------------------------- resumen


@solo_odontologo
def ficha(request, pk):
    paciente = get_object_or_404(Paciente, pk=pk)
    ctx = _contexto(request, paciente, "resumen", "ficha clínica")
    ctx.update({
        "examen": paciente.examenes.vigentes().first(),
        "evoluciones": paciente.evoluciones.vigentes().select_related("profesional")[:5],
        "n_archivos": paciente.archivos.vigentes().count(),
        "svg": odontograma.svg(paciente.denticion_efectiva,
                               paciente.odontograma.vigentes().order_by("creado_en", "id"),
                               interactivo=False),
    })
    return render(request, "clinica/ficha.html", ctx)


# ------------------------------------------------------------ antecedentes


@solo_odontologo
def antecedentes(request, pk):
    paciente = get_object_or_404(Paciente, pk=pk)
    actuales = Antecedentes.vigentes_de(paciente)
    form = FichaDinamicaForm(
        request.POST or None, secciones=campos_ficha.ANTECEDENTES, inicial=actuales.datos if actuales else {},
    )
    if request.method == "POST" and form.is_valid():
        datos = form.datos()
        if actuales and datos == actuales.datos:
            messages.info(request, "No hubo cambios.")
        else:
            Antecedentes.objects.create(paciente=paciente, datos=datos, creado_por=request.user)
            messages.success(request, "Antecedentes guardados. La versión anterior queda en el historial.")
        return redirect("clinica:ficha", paciente.pk)
    return render(request, "clinica/antecedentes_form.html",
                  _contexto(request, paciente, "resumen", "antecedentes", form=form))


@solo_odontologo
def antecedentes_historial(request, pk):
    paciente = get_object_or_404(Paciente, pk=pk)
    versiones = paciente.antecedentes.select_related("creado_por").order_by("-creado_en", "-id")
    return render(request, "clinica/antecedentes_historial.html",
                  _contexto(request, paciente, "resumen", "historial de antecedentes", versiones=versiones))


# ------------------------------------------------------------------ examen


@solo_odontologo
def examenes(request, pk):
    paciente = get_object_or_404(Paciente, pk=pk)
    lista = paciente.examenes.select_related("profesional", "anulado_por")
    return render(request, "clinica/examenes.html",
                  _contexto(request, paciente, "examen", "examen clínico", examenes=lista))


@solo_odontologo
def examen_nuevo(request, pk):
    paciente = get_object_or_404(Paciente, pk=pk)
    # Se parte del último examen para no reescribir lo que no cambió.
    anterior = paciente.examenes.vigentes().first()
    form = FichaDinamicaForm(request.POST or None, secciones=campos_ficha.EXAMEN,
                             inicial=anterior.datos if anterior else {})
    form_fecha = ExamenFechaForm(request.POST or None)
    if request.method == "POST" and form.is_valid() and form_fecha.is_valid():
        ExamenClinico.objects.create(
            paciente=paciente, profesional=request.user, creado_por=request.user,
            fecha=form_fecha.cleaned_data["fecha"], datos=form.datos(),
        )
        messages.success(request, "Examen guardado.")
        return redirect("clinica:examenes", paciente.pk)
    return render(request, "clinica/examen_form.html",
                  _contexto(request, paciente, "examen", "examen clínico", form=form, form_fecha=form_fecha,
                           anterior=anterior))


@solo_odontologo
@require_POST
def examen_anular(request, pk, examen_id):
    examen = get_object_or_404(ExamenClinico, pk=examen_id, paciente_id=pk)
    return _anular(request, examen, reverse("clinica:examenes", args=[pk]))


# ------------------------------------------------------------- odontograma


def _dia(valor):
    try:
        return date.fromisoformat(valor) if valor else None
    except ValueError:
        return None


def _con_color(registros):
    from .models import HallazgoOdontograma

    mapa = HallazgoOdontograma.mapa()
    for r in registros:
        r.color = odontograma.color_de(r, mapa)
        r.estilo = odontograma.estilo_muestra(r.color)
    return registros


def _orden_en_pantalla(denticion):
    """Dientes en el orden en que se ven: arcada superior de izquierda a derecha y luego la inferior."""
    filas = [odontograma.FILAS[c][0] for c, _ in odontograma.FILAS_POR_DENTICION.get(
        denticion, odontograma.FILAS_POR_DENTICION["permanente"])]
    return [d for fila in filas for d in fila]


def _linea_de_tiempo(todos):
    """Días en que cambió el odontograma, del más antiguo al más reciente, con cuántos cambios hubo."""
    altas, bajas = {}, {}
    for creado, anulado in todos.values_list("creado_en", "anulado_en"):
        dia = timezone.localdate(creado)
        altas[dia] = altas.get(dia, 0) + 1
        if anulado:
            dia = timezone.localdate(anulado)
            bajas[dia] = bajas.get(dia, 0) + 1
    return [{"dia": d, "altas": altas.get(d, 0), "bajas": bajas.get(d, 0)} for d in sorted(set(altas) | set(bajas))]


def _perio_del_diente(datos, diente, superior):
    """Lo del periodontograma para un diente, listo para mostrar: filas por cara y datos sueltos."""
    from . import periodontograma

    d = ((datos or {}).get("dientes") or {}).get(str(diente))
    if not d:
        return None
    filas = []
    for cara, nombre in (("v", "Vestibular"), ("l", "Palatino" if superior else "Lingual")):
        c = d.get(cara) or {}
        ps = (c.get("ps") or [None] * 3)[:3]
        mg = (c.get("mg") or [None] * 3)[:3]
        nic = [p + (m or 0) if p is not None else None for p, m in zip(ps, mg)]
        filas.append({
            "nombre": nombre, "ps": ps, "mg": mg, "nic": nic,
            "sangrado": (c.get("sangrado") or [False] * 3)[:3],
            "placa": (c.get("placa") or [False] * 3)[:3],
            "supuracion": (c.get("supuracion") or [False] * 3)[:3],
        })
    furcas = [f"{k.upper()} grado {v}" for k, v in (d.get("furca") or {}).items() if v]
    hay_algo = (any(v is not None for f in filas for v in f["ps"] + f["mg"])
                or any(v for f in filas for v in f["sangrado"] + f["placa"] + f["supuracion"])
                or d.get("movilidad") is not None or d.get("pronostico") or furcas
                or d.get("estado") in ("ausente", "implante"))
    return {
        "estado": d.get("estado") or "presente",
        "movilidad": d.get("movilidad"),
        "pronostico": periodontograma.PRONOSTICOS.get(d.get("pronostico") or ""),
        "furcas": furcas,
        "filas": filas,
        "hay_algo": hay_algo,
    }


def _panel_diente(paciente, diente, visibles, todos, dia, denticion, form):
    """Todo lo del diente: dibujo grande, marcas, historia, plan, evoluciones, anexos y periodoncia."""
    from . import periodontograma
    from .models import Anexo, HallazgoOdontograma, ItemPlan

    del_diente = [r for r in visibles if r.diente == diente]
    estado = odontograma.resumen_por_diente(del_diente).get(diente)
    orden = _orden_en_pantalla(denticion)
    i = orden.index(diente) if diente in orden else 0
    caras = odontograma.posicion_de_caras(diente)
    anterior_boca = diente % 10 <= 3
    etiquetas = {"O": "Incisal" if anterior_boca else "Oclusal", "M": "Mesial", "D": "Distal", "V": "Vestibular",
                 "C": "Cervical",
                 "L": "Palatino" if anat.es_superior(diente) else "Lingual"}
    historia = (todos.filter(diente=diente).select_related("creado_por", "anulado_por", "evolucion")
                .order_by("-creado_en", "-id"))
    items = (ItemPlan.objects.vigentes().filter(plan__paciente=paciente, diente=diente)
             .select_related("prestacion", "plan", "evolucion").order_by("-plan__creado_en", "fase", "orden"))
    evoluciones = (Evolucion.objects.vigentes().filter(paciente=paciente)
                   .filter(Q(items_realizados__diente=diente) | Q(registros_odontograma__diente=diente))
                   .select_related("profesional").distinct().order_by("-fecha")[:10])
    anexos = [a for a in Anexo.vigentes_de(paciente) if a.diente == diente]
    perio_anexo = next((a for a in Anexo.vigentes_de(paciente) if a.tipo == "periodoncia"), None)
    perio = _perio_del_diente(perio_anexo.periodontograma, diente, anat.es_superior(diente)) if perio_anexo else None
    hallazgos = [(h, odontograma.estilo_muestra(h.color) if h.color else "") for h in
                 HallazgoOdontograma.objects.filter(activo=True)]
    return {
        "diente": diente,
        "nombre": odontograma.nombre_diente(diente),
        "svg": odontograma.diente_grande(diente, estado),
        "anterior": orden[i - 1] if i > 0 else None,
        "siguiente": orden[i + 1] if i + 1 < len(orden) else None,
        "pad": [[(c, etiquetas.get(c, "")) for c in fila] for fila in (
            ("", caras["arriba"], "C" if caras["arriba"] == "V" else ""), (caras["izquierda"], "O", caras["derecha"]),
            ("", caras["abajo"], "C" if caras["abajo"] == "V" else ""))],
        "superior": anat.es_superior(diente),
        "registros": _con_color(sorted(del_diente, key=lambda r: r.creado_en)),
        "historia": _con_color(list(historia)),
        "items": items,
        "evoluciones": evoluciones,
        "anexos": anexos,
        "perio": perio,
        "perio_anexo": perio_anexo,
        "hallazgos": hallazgos,
        "tipos": TipoRegistro.choices,
        "colores": odontograma.COLORES,
        "form": form if form is not None and str(form["diente"].value() or "") == str(diente) else None,
        "solo_lectura": bool(dia),
    }


@solo_odontologo
def ver_odontograma(request, pk):
    paciente = get_object_or_404(Paciente, pk=pk)
    denticion = request.GET.get("denticion") or paciente.denticion_efectiva
    if denticion not in Denticion.values:
        denticion = paciente.denticion_efectiva
    dientes = odontograma.dientes_de(denticion)

    todos = RegistroOdontograma.objects.filter(paciente=paciente)
    dia = _dia(request.GET.get("dia"))
    if dia:
        visibles = todos.version_al(dia)
    else:
        visibles = todos.vigentes()
    visibles = list(visibles.select_related("creado_por", "evolucion").order_by("creado_en", "id"))

    form = RegistroOdontogramaForm(request.POST or None, dientes=dientes,
                                   initial={"diente": request.GET.get("diente")})
    if request.method == "POST" and not dia and form.is_valid():
        registro = form.save(commit=False)
        registro.paciente = paciente
        registro.creado_por = request.user
        registro.full_clean()
        registro.save()
        messages.success(request, f"Registrado en el diente {registro.diente}: {registro.hallazgo}.")
        return redirect(f"{reverse('clinica:odontograma', args=[pk])}?denticion={denticion}&diente={registro.diente}")

    abierto = request.POST.get("diente") if request.method == "POST" else request.GET.get("diente")
    try:
        abierto = int(abierto) if abierto else None
    except ValueError:
        abierto = None
    panel = None
    if abierto in dientes:
        panel = _panel_diente(paciente, abierto, visibles, todos, dia, denticion,
                              form if request.method == "POST" else RegistroOdontogramaForm(
                                  dientes=dientes, initial={"diente": abierto, "tipo": TipoRegistro.DIAGNOSTICO}))
        panel.update(paciente=paciente, denticion=denticion, dia=dia)
        if request.GET.get("parcial"):
            return render(request, "clinica/_panel_diente.html", panel)
        panel = render_to_string("clinica/_panel_diente.html", panel, request=request)

    linea = _linea_de_tiempo(todos)
    if dia:
        cambios_del_dia = _con_color(list(
            todos.filter(Q(creado_en__date=dia) | Q(anulado_en__date=dia)).order_by("diente", "creado_en")))
    else:
        cambios_del_dia = []
    dias = [x["dia"] for x in linea]
    pos = dias.index(dia) if dia in dias else None
    return render(request, "clinica/odontograma.html", _contexto(
        request, paciente, "odontograma", "odontograma",
        svg=odontograma.svg(denticion, visibles),
        registros=_con_color(sorted(visibles, key=lambda r: (r.diente, r.creado_en))),
        anulados=todos.anulados().select_related("anulado_por").order_by("-anulado_en")[:30] if not dia else [],
        versiones=todos.versiones(),
        linea=linea,
        dia_anterior=(dias[pos - 1] if pos else None) if dia else (dias[-1] if dias else None),
        dia_siguiente=(dias[pos + 1] if pos is not None and pos + 1 < len(dias) else None) if dia else None,
        cambios_del_dia=cambios_del_dia,
        panel_html=panel,
        dia=dia,
        denticion=denticion,
        denticiones=Denticion.choices,
        edad_mixta=EDAD_MIXTA_DESDE,
        edad_permanente=EDAD_PERMANENTE_DESDE,
        colores=odontograma.COLORES,
    ))


@solo_odontologo
@require_POST
def odontograma_denticion(request, pk):
    """Fija a mano la dentición del paciente, o la devuelve a automática (por edad)."""
    paciente = get_object_or_404(Paciente, pk=pk)
    valor = request.POST.get("denticion", "")
    if valor and valor not in Denticion.values:
        messages.error(request, "Dentición no válida.")
    else:
        paciente.denticion = valor
        paciente.save(update_fields=["denticion"])
        if valor:
            messages.success(request, f"Dentición fijada: {Denticion(valor).label}.")
        else:
            messages.success(request, f"Dentición automática por edad: {paciente.get_denticion_efectiva_display()}.")
    return redirect("clinica:odontograma", pk)


@solo_odontologo
@require_POST
def odontograma_anular(request, pk, registro_id):
    registro = get_object_or_404(RegistroOdontograma, pk=registro_id, paciente_id=pk)
    destino = reverse("clinica:odontograma", args=[pk])
    extra = {k: request.GET[k] for k in ("denticion", "diente") if request.GET.get(k)}
    if extra:
        destino += "?" + urlencode(extra)
    return _anular(request, registro, destino)


# ------------------------------------------------------------- evoluciones


@solo_odontologo
def evoluciones(request, pk):
    paciente = get_object_or_404(Paciente, pk=pk)
    inicial = {}
    if request.GET.get("item"):
        inicial["items"] = request.GET.getlist("item")
    form = EvolucionForm(request.POST or None, paciente=paciente, initial=inicial)
    proxima = _form_proxima_cita(request, paciente)
    control = ControlEnEvolucionForm(request.POST or None, paciente=paciente)
    if (request.method == "POST" and form.is_valid() and (not proxima.is_bound or proxima.is_valid())
            and control.is_valid()):
        with transaction.atomic():
            evolucion = form.save(commit=False)
            evolucion.paciente = paciente
            evolucion.profesional = request.user
            evolucion.creado_por = request.user
            evolucion.save()
            items = form.cleaned_data.get("items") or []
            evolucion.marcar_items(items, request.user)
            evolucion.anexos_revisados.set(form.anexos_revisados)
            cita = _guardar_proxima_cita(request, proxima)
            nuevos = _guardar_controles(request, evolucion, items, control)
        n = len(items)
        messages.success(request, "Evolución registrada." + (f" {n} ítem{'s' if n != 1 else ''} del plan marcado{'s' if n != 1 else ''} como realizado{'s' if n != 1 else ''}." if n else ""))
        if cita:
            messages.success(request, f"Próxima cita agendada: {fecha_hora(cita.inicio)} con {cita.profesional}.")
            correo.avisar(request, cita)
            calendario_odontologo.avisar(request, cita)
        for c in nuevos:
            messages.success(request, f"Control en la lista para llamarlo el {c.fecha:%d/%m/%Y}: {c.motivo}.")
        return redirect("clinica:evoluciones", paciente.pk)
    lista = (paciente.evoluciones.select_related("profesional", "cita", "anulado_por", "plan")
             .prefetch_related("archivos", "items_realizados__prestacion", "anexos_revisados", "firmas", "recipes",
                               "controles"))
    proximas = (paciente.citas.filter(inicio__gte=timezone.now())
                .exclude(estado__in=[EstadoCita.CANCELADA, EstadoCita.NO_ASISTIO])
                .select_related("profesional").order_by("inicio")[:3])
    pendientes = [
        {"id": i.pk, "texto": resumen_pendientes([i])[0], "plan": i.plan_id, "fase": i.fase}
        for i in items_pendientes(paciente)
    ]
    return render(request, "clinica/evoluciones.html",
                  _contexto(request, paciente, "evoluciones", "evoluciones", form=form, evoluciones=lista,
                            proxima=proxima, proximas=proximas, pendientes=pendientes, control=control))


def _form_proxima_cita(request, paciente):
    """Formulario de la próxima cita: solo se valida si el odontólogo marcó «Agendar»."""
    if request.method == "POST" and request.POST.get("proxima-agendar"):
        form = ProximaCitaForm(request.POST, paciente=paciente)
        ya_hechos = {int(v) for v in request.POST.getlist("items") if v.isdigit()}
        motivo, plan = resumen_pendientes(i for i in items_pendientes(paciente) if i.pk not in ya_hechos)
        form.instance.plan = plan
        form.motivo_sugerido = motivo
        return form
    motivo, _ = resumen_pendientes(items_pendientes(paciente))
    return ProximaCitaForm(paciente=paciente, initial={"profesional": request.user, "motivo": motivo})


def _guardar_controles(request, evolucion, items, form):
    """Controles de la sesión: los que piden los tratamientos hechos, el que fijó el odontólogo y los cumplidos."""
    controles.cumplidos_en_evolucion(evolucion, form.cleaned_data.get("cumplidos") or [], request.user)
    nuevos = controles.controles_por_tratamientos(evolucion, items, request.user)
    fecha = form.cleaned_data.get("fecha")
    if not fecha and form.cleaned_data.get("control_cantidad"):
        fecha = intervalos.sumar(timezone.localtime(evolucion.fecha).date(), form.cleaned_data["control_cantidad"],
                                 form.cleaned_data["control_unidad"])
    if fecha:
        nuevos.append(Control.objects.create(
            paciente=evolucion.paciente, fecha=fecha, motivo=form.cleaned_data["motivo"],
            profesional=request.user, evolucion=evolucion, creado_por=request.user,
        ))
    return nuevos


def _guardar_proxima_cita(request, form):
    if not form.is_bound:
        return None
    cita = form.save(commit=False)
    if not cita.motivo:
        cita.motivo = form.motivo_sugerido
    cita.creado_por = request.user
    cita.save()
    return cita


@solo_odontologo
@require_POST
def evolucion_anular(request, pk, evolucion_id):
    evolucion = get_object_or_404(Evolucion, pk=evolucion_id, paciente_id=pk)
    return _anular(request, evolucion, reverse("clinica:evoluciones", args=[pk]))


# ---------------------------------------------------------------- archivos


@solo_odontologo
def archivos(request, pk):
    paciente = get_object_or_404(Paciente, pk=pk)
    form = ArchivoForm(request.POST or None, request.FILES or None, paciente=paciente)
    if request.method == "POST" and form.is_valid():
        archivo = form.save(commit=False)
        archivo.paciente = paciente
        archivo.creado_por = request.user
        archivo.save()
        messages.success(request, "Archivo subido.")
        return redirect("clinica:archivos", paciente.pk)
    tipo = request.GET.get("tipo", "")
    lista = paciente.archivos.select_related("creado_por", "evolucion", "anulado_por")
    if tipo:
        lista = lista.filter(tipo=tipo)
    return render(request, "clinica/archivos.html",
                  _contexto(request, paciente, "archivos", "archivos", form=form, archivos=lista, tipo=tipo))


@solo_odontologo
def archivo_ver(request, pk, archivo_id):
    """Entrega el archivo solo a odontólogos. Los archivos nunca tienen URL pública."""
    archivo = get_object_or_404(Archivo, pk=archivo_id, paciente_id=pk)
    registrar_acceso(request, archivo.paciente, f"archivo {archivo.pk}")
    try:
        fichero = archivo.archivo.open("rb")
    except FileNotFoundError:
        raise Http404("El archivo no está en el servidor.")
    nombre = archivo.archivo.name.rsplit("/", 1)[-1]
    tipo, _ = mimetypes.guess_type(nombre)
    en_linea = bool(tipo) and (tipo.startswith("image/") or tipo == "application/pdf")
    respuesta = FileResponse(fichero, as_attachment=not en_linea, filename=nombre,
                             content_type=tipo or "application/octet-stream")
    respuesta["Cache-Control"] = "private, no-store"
    respuesta["X-Content-Type-Options"] = "nosniff"
    return respuesta


@solo_odontologo
@require_POST
def archivo_anular(request, pk, archivo_id):
    archivo = get_object_or_404(Archivo, pk=archivo_id, paciente_id=pk)
    return _anular(request, archivo, reverse("clinica:archivos", args=[pk]))
