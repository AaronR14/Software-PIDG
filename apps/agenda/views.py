"""Agenda: semana o día, crear y mover citas, cambiar estado y recordatorio por WhatsApp."""

from datetime import date, datetime, timedelta

from django.conf import settings
from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from apps.cuentas.permisos import cualquier_rol, solo_administrador
from apps.pacientes.models import Paciente

from . import correo, google_calendar
from .forms import CitaForm, odontologos
from .google_calendar import avisar_google
from .models import Cita, EstadoCita
from .whatsapp import enlace_recordatorio

# Estados que solo tienen sentido cuando la hora de la cita ya llegó.
ESTADOS_DESPUES_DE_INICIO = {EstadoCita.ATENDIDA, EstadoCita.NO_ASISTIO}
# Botones de cambio rápido que se muestran en cada cita, según su estado actual.
SIGUIENTES = {
    EstadoCita.AGENDADA: [EstadoCita.CONFIRMADA, EstadoCita.ATENDIDA, EstadoCita.NO_ASISTIO, EstadoCita.CANCELADA],
    EstadoCita.CONFIRMADA: [EstadoCita.ATENDIDA, EstadoCita.NO_ASISTIO, EstadoCita.CANCELADA],
    EstadoCita.ATENDIDA: [],
    EstadoCita.NO_ASISTIO: [EstadoCita.AGENDADA],
    EstadoCita.CANCELADA: [EstadoCita.AGENDADA],
}


def _fecha_param(request, nombre):
    try:
        return date.fromisoformat(request.GET.get(nombre, ""))
    except ValueError:
        return timezone.localdate()


def _volver(request, defecto):
    siguiente = request.POST.get("siguiente") or request.GET.get("siguiente")
    if siguiente and url_has_allowed_host_and_scheme(siguiente, {request.get_host()}, request.is_secure()):
        return siguiente
    return defecto


def _preparar(citas, ahora):
    """Agrega a cada cita los datos que la plantilla necesita para sus botones."""
    for c in citas:
        c.empezo = c.inicio <= ahora
        c.siguientes = [
            (e, EstadoCita(e).label) for e in SIGUIENTES.get(c.estado, [])
            if c.empezo or e not in ESTADOS_DESPUES_DE_INICIO
        ]
        c.puede_recordar = (
            bool(c.paciente.telefono) and not c.empezo
            and c.estado in (EstadoCita.AGENDADA, EstadoCita.CONFIRMADA)
        )
    return citas


def _filtro_profesional(request):
    """Odontólogo elegido en el filtro de la agenda, o None para ver a todos.

    Sin parámetro (o con `?profesional=todos`) se ve a todos los odontólogos,
    también si quien entra es odontólogo: así ninguna cita queda oculta.
    """
    valor = request.GET.get("profesional") or ""
    if valor.isdigit():
        return odontologos().filter(pk=valor).first()
    return None


def _contexto_filtro(request, profesional):
    return {
        "profesional": profesional,
        "odontologos": odontologos(),
        "param_profesional": f"&profesional={profesional.pk if profesional else 'todos'}",
    }


def _otras_citas(desde, hasta, profesional):
    """Citas no canceladas de otros odontólogos en el rango, cuando la agenda está filtrada.

    Sirve para avisar que hay más citas que no se ven con el filtro puesto
    (por ejemplo, una cita que el odontólogo agendó a nombre de un colega).
    """
    if not profesional:
        return 0
    inicio = timezone.make_aware(datetime.combine(desde, datetime.min.time()))
    fin = timezone.make_aware(datetime.combine(hasta, datetime.min.time()))
    return (Cita.objects.filter(inicio__gte=inicio, inicio__lt=fin).exclude(profesional=profesional)
            .exclude(estado=EstadoCita.CANCELADA).count())


def _citas_entre(desde, hasta, profesional=None):
    inicio = timezone.make_aware(datetime.combine(desde, datetime.min.time()))
    fin = timezone.make_aware(datetime.combine(hasta, datetime.min.time()))
    qs = Cita.objects.filter(inicio__gte=inicio, inicio__lt=fin).select_related("paciente", "profesional")
    if profesional:
        qs = qs.filter(profesional=profesional)
    return list(qs)


@cualquier_rol
def semana(request):
    ref = _fecha_param(request, "fecha")
    lunes = ref - timedelta(days=ref.weekday())
    hoy = timezone.localdate()
    profesional = _filtro_profesional(request)
    citas = _preparar(_citas_entre(lunes, lunes + timedelta(days=7), profesional), timezone.now())

    dias = []
    for i in range(7):
        d = lunes + timedelta(days=i)
        del_dia = [c for c in citas if timezone.localtime(c.inicio).date() == d]
        if i == 6 and not del_dia:
            continue  # el domingo solo aparece si tiene citas
        dias.append({"fecha": d, "citas": del_dia, "es_hoy": d == hoy})

    return render(request, "agenda/semana.html", {
        "lunes": lunes,
        "domingo": lunes + timedelta(days=6),
        "anterior": lunes - timedelta(days=7),
        "siguiente": lunes + timedelta(days=7),
        "hoy": hoy,
        "dias": dias,
        "total": len([c for c in citas if c.estado != EstadoCita.CANCELADA]),
        "otras": _otras_citas(lunes, lunes + timedelta(days=7), profesional),
        "volver": request.get_full_path(),
        **_contexto_filtro(request, profesional),
    })


def _laboratorio_sin_llegar(citas):
    """Órdenes de laboratorio de los pacientes del día que todavía no han vuelto al consultorio."""
    from apps.laboratorio.models import Estado, OrdenLaboratorio

    pacientes = {c.paciente_id for c in citas if c.estado != "cancelada"}
    if not pacientes:
        return []
    return list(OrdenLaboratorio.objects.vigentes().filter(
        paciente_id__in=pacientes, estado__in=(Estado.POR_ENVIAR, Estado.ENVIADA),
    ).select_related("paciente", "laboratorio").order_by("paciente__apellidos", "entrega_fecha"))


@cualquier_rol
def dia(request):
    d = _fecha_param(request, "fecha")
    profesional = _filtro_profesional(request)
    citas = _preparar(_citas_entre(d, d + timedelta(days=1), profesional), timezone.now())
    return render(request, "agenda/dia.html", {
        "dia": d,
        "anterior": d - timedelta(days=1),
        "siguiente": d + timedelta(days=1),
        "hoy": timezone.localdate(),
        "citas": citas,
        "otras": _otras_citas(d, d + timedelta(days=1), profesional),
        "lab_pendiente": _laboratorio_sin_llegar(citas),
        "volver": request.get_full_path(),
        **_contexto_filtro(request, profesional),
    })


@cualquier_rol
def nueva(request):
    inicial = {}
    if request.GET.get("paciente"):
        inicial["paciente"] = Paciente.objects.filter(pk=request.GET["paciente"]).first()
    if request.GET.get("motivo"):
        inicial["motivo"] = request.GET["motivo"][:200]
    if request.GET.get("fecha"):
        inicial["fecha"] = _fecha_param(request, "fecha")
    if request.GET.get("profesional", "").isdigit():
        inicial["profesional"] = odontologos().filter(pk=request.GET["profesional"]).first()
    elif request.user.es_odontologo:
        inicial["profesional"] = request.user
    control = _control_a_agendar(request)
    if control:
        inicial.setdefault("paciente", control.paciente)
        inicial.setdefault("motivo", control.motivo)
        if control.profesional_id and "profesional" not in request.GET:
            inicial["profesional"] = control.profesional
    form = CitaForm(request.POST or None, initial=inicial)
    if request.method == "POST" and form.is_valid():
        cita = form.save(commit=False)
        cita.creado_por = request.user
        cita.save()
        messages.success(request, f"Cita agendada para {cita.paciente.nombre_completo}.")
        avisar_google(request, cita)
        correo.avisar(request, cita)
        if control and control.paciente_id == cita.paciente_id:
            control.vincular_cita(cita)
            return redirect(_volver(request, _semana_de(cita)))
        return redirect(_semana_de(cita))
    return render(request, "agenda/form.html", {"form": form, "control": control})


def _control_a_agendar(request):
    """Control (recall) desde el que se agenda: la cita queda unida a él."""
    from apps.controles.models import Control

    pk = request.GET.get("control", "")
    if not pk.isdigit():
        return None
    control = Control.objects.select_related("paciente", "profesional").filter(pk=pk).first()
    return control if control and control.abierto else None


@cualquier_rol
def editar(request, pk):
    cita = get_object_or_404(Cita.objects.select_related("paciente"), pk=pk)
    inicio_antes = cita.inicio
    antes = correo.foto(cita)
    form = CitaForm(request.POST or None, instance=cita)
    if request.method == "POST" and form.is_valid():
        cita = form.save(commit=False)
        if cita.inicio != inicio_antes:
            cita.recordatorio_enviado_en = None  # cambió la hora: hay que avisar de nuevo
        if cita.estado in ESTADOS_DESPUES_DE_INICIO and cita.inicio > timezone.now():
            form.add_error("estado", "Esta cita todavía no empieza.")
        else:
            cita.save()
            messages.success(request, "Cita actualizada.")
            avisar_google(request, cita)
            correo.avisar(request, cita, antes)
            return redirect(_semana_de(cita))
    return render(request, "agenda/form.html", {"form": form, "cita": cita})


@require_POST
@cualquier_rol
def cambiar_estado(request, pk):
    cita = get_object_or_404(Cita.objects.select_related("paciente"), pk=pk)
    nuevo = request.POST.get("estado")
    if nuevo not in EstadoCita.values:
        messages.error(request, "Estado no válido.")
    elif nuevo in ESTADOS_DESPUES_DE_INICIO and cita.inicio > timezone.now():
        messages.error(request, "No se puede marcar como atendida o no asistió una cita que aún no empieza.")
    else:
        antes = correo.foto(cita)
        cita.estado = nuevo
        cita.save(update_fields=["estado"])
        messages.success(request, f"{cita.paciente.nombre_completo}: {cita.get_estado_display().lower()}.")
        avisar_google(request, cita)
        correo.avisar(request, cita, antes)
    return redirect(_volver(request, _semana_de(cita)))


@require_POST
@cualquier_rol
def recordatorio(request, pk):
    """Marca el recordatorio como enviado y abre WhatsApp con el mensaje escrito."""
    cita = get_object_or_404(Cita.objects.select_related("paciente"), pk=pk)
    enlace = enlace_recordatorio(cita)
    if not enlace:
        messages.error(request, f"{cita.paciente.nombre_completo} no tiene teléfono registrado.")
        return redirect(_volver(request, _semana_de(cita)))
    cita.recordatorio_enviado_en = timezone.now()
    cita.save(update_fields=["recordatorio_enviado_en"])
    return redirect(enlace)


@solo_administrador
def google(request):
    """Estado de la conexión con Google Calendar: probar y reintentar (solo administrador)."""
    if request.method == "POST":
        accion = request.POST.get("accion")
        try:
            google_calendar.probar_conexion()
        except google_calendar.ErrorGoogle as e:
            messages.error(request, f"No se pudo conectar: {e}")
            return redirect("agenda:google")
        if accion == "probar":
            messages.success(request, "Conexión correcta: el programa puede escribir en el calendario.")
        else:
            bien, mal = google_calendar.sincronizar_pendientes(todas=accion == "todas")
            texto = f"{bien} cita{'s' if bien != 1 else ''} copiada{'s' if bien != 1 else ''} a Google Calendar."
            if mal:
                messages.warning(request, f"{texto} {mal} con error: revisa la lista de abajo.")
            else:
                messages.success(request, texto)
        return redirect("agenda:google")
    desde = timezone.make_aware(datetime.combine(timezone.localdate(), datetime.min.time()))
    futuras = Cita.objects.filter(inicio__gte=desde)
    return render(request, "agenda/google.html", {
        "configurado": google_calendar.configurado(),
        "calendario": settings.GOOGLE_CALENDAR_ID,
        "correo": google_calendar.correo_cuenta_servicio(),
        "pendientes": futuras.exclude(google_estado="ok").exclude(estado=EstadoCita.CANCELADA).count(),
        "con_error": futuras.filter(google_estado="error").select_related("paciente", "profesional")[:20],
    })


@solo_administrador
def correo_config(request):
    """Estado del correo a pacientes y envío de prueba (solo administrador)."""
    if request.method == "POST":
        destino = request.POST.get("destino", "").strip()
        if not destino:
            messages.error(request, "Escribe a qué correo enviar la prueba.")
        else:
            try:
                correo.probar(destino)
            except correo.ErrorCorreo as e:
                messages.error(request, str(e))
            else:
                messages.success(request, f"Correo de prueba enviado a {destino}. Revisa esa bandeja (y la de spam).")
        return redirect("agenda:correo")
    desde = timezone.now()
    return render(request, "agenda/correo.html", {
        "configurado": correo.configurado(),
        "remitente": settings.CORREO_USUARIO,
        "servidor": settings.EMAIL_HOST,
        "direccion": settings.CONSULTORIO_DIRECCION,
        "telefono": settings.CONSULTORIO_TELEFONO,
        "con_error": (Cita.objects.filter(inicio__gte=desde, enviar_correo=True).exclude(correo_error="")
                      .select_related("paciente")[:20]),
    })


def _semana_de(cita):
    from django.urls import reverse

    url = f"{reverse('agenda:semana')}?fecha={timezone.localtime(cita.inicio).date().isoformat()}"
    return f"{url}&profesional={cita.profesional_id or 'todos'}"
