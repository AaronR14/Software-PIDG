"""Agenda: mes, semana o día, crear y mover citas, cambiar estado y recordatorio por WhatsApp."""

from datetime import date, datetime, timedelta

from django.conf import settings
from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from apps.cuentas.permisos import cualquier_rol, solo_administrador
from apps.pacientes.models import Paciente

from . import calendario_odontologo, correo, grilla
from .forms import CitaForm, odontologos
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
    from apps.avisos.servicios import dias_a_recordar

    dias_recordar = set(dias_a_recordar(timezone.localdate()))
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
        c.correo_recordado = (c.recordatorio_correo_para == c.inicio and not c.recordatorio_correo_error)
        # Cita de mañana que nadie ha recordado (ni WhatsApp, ni correo, ni confirmada): se marca en la agenda.
        c.por_recordar = (c.estado == EstadoCita.AGENDADA and not c.recordatorio_enviado_en and not c.correo_recordado
                          and timezone.localtime(c.inicio).date() in dias_recordar)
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
    lista = list(odontologos())
    orden = {o.pk: i for i, o in enumerate(lista)}
    cuadricula = grilla.armar(dias, orden, timezone.now())
    presentes = {c.profesional_id for c in citas if c.estado != EstadoCita.CANCELADA}

    return render(request, "agenda/semana.html", {
        "grilla": cuadricula,
        "colores": [(o, grilla.color_de(o.pk, orden)) for o in lista if o.pk in presentes],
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


@cualquier_rol
def mes(request):
    """Mes completo en cuadrícula: cuántas citas tiene cada día y las primeras de ellas."""
    ref = _fecha_param(request, "fecha")
    primero = ref.replace(day=1)
    siguiente = (primero + timedelta(days=32)).replace(day=1)
    anterior = (primero - timedelta(days=1)).replace(day=1)
    desde = primero - timedelta(days=primero.weekday())  # lunes de la primera semana
    hasta = siguiente + timedelta(days=(7 - siguiente.weekday()) % 7)  # lunes después del mes
    hoy = timezone.localdate()
    profesional = _filtro_profesional(request)
    citas = [c for c in _citas_entre(desde, hasta, profesional) if c.estado != EstadoCita.CANCELADA]
    por_dia = {}
    for c in sorted(citas, key=lambda c: c.inicio):
        por_dia.setdefault(timezone.localtime(c.inicio).date(), []).append(c)
    con_domingo = any(d.weekday() == 6 for d in por_dia)

    semanas = []
    d = desde
    while d < hasta:
        semana = []
        for i in range(7):
            dia = d + timedelta(days=i)
            if i == 6 and not con_domingo:
                continue  # el domingo solo aparece si el mes tiene citas en domingo
            del_dia = por_dia.get(dia, [])
            semana.append({"fecha": dia, "citas": del_dia[:3], "mas": max(len(del_dia) - 3, 0),
                           "total": len(del_dia), "es_hoy": dia == hoy, "fuera": dia.month != primero.month})
        semanas.append(semana)
        d += timedelta(days=7)

    return render(request, "agenda/mes.html", {
        "primero": primero,
        "anterior": anterior,
        "siguiente": siguiente,
        "hoy": hoy,
        "semanas": semanas,
        "nombres_dias": ["Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado", "Domingo"][:7 if con_domingo else 6],
        "total": sum(1 for c in citas if timezone.localtime(c.inicio).date().month == primero.month),
        "otras": _otras_citas(primero, siguiente, profesional),
        **_contexto_filtro(request, profesional),
    })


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
        "volver": request.get_full_path(),
        **_contexto_filtro(request, profesional),
    })


@cualquier_rol
def recordar(request):
    """Citas de mañana para recordar: el correo sale solo; WhatsApp lo envía recepción con un toque."""
    from apps.avisos import servicios
    from apps.avisos.models import ConfigAvisos

    hoy = timezone.localdate()
    citas = _preparar(list(servicios.citas_de_manana(hoy)), timezone.now())
    config = ConfigAvisos.actual()
    for c in citas:
        c.correo_saldra = (correo.configurado() and config.recordar_citas and c.enviar_correo
                           and bool(c.paciente.email) and not c.correo_recordado and not c.recordatorio_correo_error)
    return render(request, "agenda/recordar.html", {
        "citas": citas, "dias": servicios.dias_a_recordar(hoy), "hora_avisos": config.hora,
        "pendientes": sum(1 for c in citas if not (c.recordatorio_enviado_en or c.correo_recordado
                                                    or c.estado == EstadoCita.CONFIRMADA)),
        "volver": request.get_full_path(),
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
    try:
        inicial["hora"] = datetime.strptime(request.GET.get("hora", ""), "%H:%M").time()
    except ValueError:
        pass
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
        correo.avisar(request, cita)
        calendario_odontologo.avisar(request, cita)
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
            correo.avisar(request, cita, antes)
            calendario_odontologo.avisar(request, cita, antes)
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
        correo.avisar(request, cita, antes)
        calendario_odontologo.avisar(request, cita, antes)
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
def correo_config(request):
    """Estado del correo a pacientes, calendario de cada odontólogo y envíos de prueba (solo administrador)."""
    from apps.cuentas.models import Rol, Usuario

    odontologos_todos = Usuario.objects.filter(rol=Rol.ODONTOLOGO, is_active=True).order_by("first_name", "last_name")
    if request.method == "POST":
        accion = request.POST.get("accion", "")
        if accion == "calendarios":
            _guardar_calendarios(request, odontologos_todos)
        elif accion == "avisos":
            _guardar_avisos(request)
        elif accion == "enviar_controles":
            _enviar_controles_ya(request)
        elif accion in ("probar_calendario", "enviar_pendientes"):
            odo = odontologos_todos.filter(pk=request.POST.get("odontologo") or 0).first()
            if not odo:
                messages.error(request, "Odontólogo no encontrado.")
            elif accion == "probar_calendario":
                try:
                    calendario_odontologo.prueba(odo)
                except correo.ErrorCorreo as e:
                    messages.error(request, str(e))
                else:
                    messages.success(request, f"Prueba enviada a {odo.correo_calendario}. En unos minutos debe aparecer "
                                              f"un evento dentro de una hora en el calendario de {odo}.")
            else:
                enviadas, errores = calendario_odontologo.enviar_pendientes(odo)
                if enviadas:
                    messages.success(request, f"{enviadas} cita{'s' if enviadas != 1 else ''} enviada"
                                              f"{'s' if enviadas != 1 else ''} al calendario de {odo}.")
                if errores:
                    messages.warning(request, f"{len(errores)} no salieron. {errores[0]}")
                if not enviadas and not errores:
                    messages.info(request, f"{odo} ya tenía todas sus próximas citas en su calendario.")
        else:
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
    filas = [{"u": u, "pendientes": calendario_odontologo.pendientes(u).count()} for u in odontologos_todos]
    return render(request, "agenda/correo.html", {
        "configurado": correo.configurado(),
        "remitente": settings.CORREO_USUARIO,
        "servidor": settings.EMAIL_HOST,
        "direccion": settings.CONSULTORIO_DIRECCION,
        "telefono": settings.CONSULTORIO_TELEFONO,
        "con_error": (Cita.objects.filter(inicio__gte=desde, enviar_correo=True).exclude(correo_error="")
                      .select_related("paciente")[:20]),
        "odontologos": filas,
        **_contexto_avisos(),
        "calendario_con_error": (Cita.objects.filter(inicio__gte=desde).exclude(calendario_error="")
                                 .select_related("paciente", "profesional")[:20]),
    })


def _contexto_avisos():
    from apps.avisos import servicios
    from apps.avisos.models import AvisoDiario, ConfigAvisos, TipoAviso

    hoy = timezone.localdate()
    return {
        "avisos": ConfigAvisos.actual(),
        "ultimo_aviso_controles": AvisoDiario.objects.filter(tipo=TipoAviso.CONTROLES).first(),
        "recordatorios": servicios.resumen_recordatorios(hoy),
        "horas_avisos": range(5, 13),
        "recordatorio_con_error": (Cita.objects.filter(inicio__gte=timezone.now()).exclude(recordatorio_correo_error="")
                                   .select_related("paciente")[:20]),
    }


def _guardar_avisos(request):
    from django.core.exceptions import ValidationError
    from django.core.validators import validate_email

    from apps.avisos.models import ConfigAvisos

    config = ConfigAvisos.actual()
    destinos = [d.strip().lower() for d in request.POST.get("correo_controles", "").replace(";", ",").split(",") if d.strip()]
    for d in destinos:
        try:
            validate_email(d)
        except ValidationError:
            messages.error(request, f"«{d}» no es un correo válido. No se guardaron los avisos.")
            return
    hora = request.POST.get("hora", "")
    config.recordar_citas = bool(request.POST.get("recordar_citas"))
    config.correo_controles = ", ".join(destinos)[:300]
    if hora.isdigit() and 5 <= int(hora) <= 12:
        config.hora = int(hora)
    config.save()
    messages.success(request, "Avisos automáticos guardados.")


def _enviar_controles_ya(request):
    from apps.avisos import servicios

    if not servicios.ConfigAvisos.actual().destinos_controles:
        messages.error(request, "Primero escribe a qué correo enviar la lista de controles y guarda.")
        return
    try:
        aviso = servicios.enviar_controles(forzar=True)
    except Exception as e:  # noqa: BLE001
        messages.error(request, f"La lista no salió. {correo._explicar(e) if isinstance(e, OSError) else e}")
    else:
        messages.success(request, f"Lista de controles enviada a {aviso.destino}.")


def _guardar_calendarios(request, odontologos_todos):
    from django.core.exceptions import ValidationError
    from django.core.validators import validate_email

    cambios = 0
    for u in odontologos_todos:
        direccion = (request.POST.get(f"cal_{u.pk}") or "").strip().lower()
        activo = bool(request.POST.get(f"activo_{u.pk}"))
        if direccion:
            try:
                validate_email(direccion)
            except ValidationError:
                messages.error(request, f"{u}: «{direccion}» no es un correo válido.")
                continue
        if (direccion, activo) != (u.correo_calendario, u.calendario_activo):
            u.correo_calendario, u.calendario_activo = direccion, activo
            u.save(update_fields=["correo_calendario", "calendario_activo"])
            cambios += 1
    if cambios:
        messages.success(request, f"Calendarios guardados ({cambios} cambio{'s' if cambios != 1 else ''}). "
                                  "Las citas nuevas o cambiadas desde ahora les llegan solas.")
    else:
        messages.info(request, "No había cambios.")


def _semana_de(cita):
    from django.urls import reverse

    url = f"{reverse('agenda:semana')}?fecha={timezone.localtime(cita.inicio).date().isoformat()}"
    return f"{url}&profesional={cita.profesional_id or 'todos'}"
