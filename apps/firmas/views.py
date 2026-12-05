"""Consentimientos informados y firma de documentos en la PC o con el teléfono del odontólogo."""

import ipaddress
import socket
from urllib.parse import urlsplit

import segno
from django.conf import settings
from django.contrib import messages
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.http import Http404, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.text import slugify
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_POST

from apps.clinica.views import _anular, _contexto
from apps.cuentas.models import Rol, registrar_acceso
from apps.cuentas.permisos import cualquier_rol, solo_odontologo
from apps.pacientes.models import Paciente

from . import documentos, pdf, servicio
from .forms import ConsentimientoForm, FirmaForm, FirmanteForm, PlantillaForm
from .models import Consentimiento, Firma, PlantillaConsentimiento, SolicitudFirma, TipoDocumento

# ------------------------------------------------------------ plantillas


@solo_odontologo
def plantillas(request):
    return render(request, "firmas/plantillas.html", {
        "plantillas": PlantillaConsentimiento.objects.all(), "zona": "precios",
    })


@solo_odontologo
def plantilla_editar(request, plantilla_id=None):
    plantilla = get_object_or_404(PlantillaConsentimiento, pk=plantilla_id) if plantilla_id else None
    form = PlantillaForm(request.POST or None, instance=plantilla)
    if request.method == "POST" and form.is_valid():
        nueva = form.save(commit=False)
        if not nueva.pk:
            nueva.creado_por = request.user
        nueva.save()
        messages.success(request, f"Plantilla «{nueva.nombre}» guardada. Los consentimientos ya generados no cambian.")
        return redirect("firmas:plantillas")
    return render(request, "firmas/plantilla_form.html", {
        "form": form, "plantilla": plantilla, "zona": "precios",
        "marcadores": PlantillaConsentimiento.MARCADORES,
    })


# ------------------------------------------------------- consentimientos


@solo_odontologo
def consentimientos(request, pk):
    paciente = get_object_or_404(Paciente, pk=pk)
    inicial = {"profesional": request.user if request.user.rol == Rol.ODONTOLOGO else None}
    form = ConsentimientoForm(request.POST or None, initial=inicial)
    if request.method == "POST" and form.is_valid():
        c = form.save(commit=False)
        plantilla = form.cleaned_data["plantilla"]
        c.paciente = paciente
        c.titulo = plantilla.nombre
        c.texto = plantilla.rellenar(paciente, c.profesional, c.detalle)
        c.creado_por = request.user
        c.save()
        messages.success(request, "Consentimiento generado. Revísalo con el paciente y pide su firma.")
        return redirect("firmas:consentimiento", paciente.pk, c.pk)
    lista = (paciente.consentimientos.select_related("profesional", "anulado_por")
             .prefetch_related("firmas"))
    for c in lista:
        c.firma_actual = next((f for f in c.firmas.all() if not f.anulado), None)
    return render(request, "firmas/consentimientos.html", _contexto(
        request, paciente, "consentimientos", "consentimientos", form=form, consentimientos=lista,
        hay_plantillas=PlantillaConsentimiento.objects.filter(activo=True).exists(),
    ))


@solo_odontologo
def consentimiento(request, pk, consentimiento_id):
    c = documentos.obtener(TipoDocumento.CONSENTIMIENTO, consentimiento_id, pk)
    return render(request, "firmas/consentimiento.html", _contexto(
        request, c.paciente, "consentimientos", "consentimiento", c=c,
        firma=documentos.firma_vigente(TipoDocumento.CONSENTIMIENTO, c),
        firmas_anuladas=c.firmas.anulados().select_related("anulado_por"),
    ))


@solo_odontologo
@require_POST
def consentimiento_anular(request, pk, consentimiento_id):
    c = get_object_or_404(Consentimiento, pk=consentimiento_id, paciente_id=pk)
    return _anular(request, c, reverse("firmas:consentimientos", args=[pk]))


# ------------------------------------------------------------------ firmar


def _documento(request, pk, tipo, objeto_id):
    if not documentos.puede_firmar(request.user, tipo):
        raise PermissionDenied
    obj = documentos.obtener(tipo, objeto_id, pk)
    if getattr(obj, "anulado", False):
        raise Http404("El documento está anulado.")
    return obj


def _ip_local():
    """IP de esta PC en la red del consultorio, para sugerirla cuando el programa corre en 127.0.0.1."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("10.255.255.255", 1))
            return s.getsockname()[0]
    except OSError:
        return None


def _es_local(host):
    host = host.split(":")[0].strip("[]")
    if host == "localhost":
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def _escucha_en(ip, puerto):
    """True si el programa también atiende en la IP de la red (se abrió con runserver 0.0.0.0)."""
    try:
        with socket.create_connection((ip, int(puerto)), timeout=0.4):
            return True
    except (OSError, ValueError):
        return False


def _enlace_telefono(request, solicitud):
    """Dirección que abrirá el teléfono y si el teléfono podrá llegar a ella.

    Si el programa se abrió en esta PC (127.0.0.1) pero también escucha en la red
    del consultorio, el QR usa la IP de la PC en la Wi-Fi y funciona sin configurar nada.
    """
    ruta = reverse("firmas:telefono", args=[solicitud.token])
    base = getattr(settings, "CONSULTORIO_URL_FIRMAS", "")
    if base:
        return base.rstrip("/") + ruta, False
    url = request.build_absolute_uri(ruta)
    partes = urlsplit(url)
    if not _es_local(partes.netloc):
        return url, False
    ip, puerto = _ip_local(), partes.port or request.get_port()
    if ip and _escucha_en(ip, puerto):
        return partes._replace(netloc=f"{ip}:{puerto}").geturl(), False
    return url, True


@cualquier_rol
def firmar(request, pk, tipo, objeto_id):
    obj = _documento(request, pk, tipo, objeto_id)
    paciente = obj.paciente
    menor = paciente.edad is not None and paciente.edad < 18
    inicial = {"calidad": Firma.Calidad.REPRESENTANTE if menor else Firma.Calidad.PACIENTE,
               "firmante": "" if menor else paciente.nombre_completo,
               "cedula_firmante": "" if menor else (paciente.cedula or "")}
    form = FirmaForm(request.POST or None, initial=inicial)
    if request.method == "POST" and form.is_valid():
        try:
            firma = servicio.registrar(request, tipo, obj, form.cleaned_data, request.user, Firma.Medio.PANTALLA)
        except ValidationError as e:
            form.add_error(None, e)
        else:
            messages.success(request, f"Firma de {firma.firmante} guardada.")
            return redirect(documentos.url_volver(tipo, obj, request.user))

    solicitud = None
    if request.GET.get("solicitud", "").isdigit():
        solicitud = SolicitudFirma.objects.filter(pk=request.GET["solicitud"], tipo=tipo, objeto_id=obj.pk).first()
    ctx = {
        "obj": obj, "tipo": tipo, "paciente": paciente, "form": form, "menor": menor,
        "titulo": documentos.titulo_de(tipo, obj), "texto": documentos.texto_de(tipo, obj),
        "firma": documentos.firma_vigente(tipo, obj), "volver": documentos.url_volver(tipo, obj, request.user),
        "solicitud": solicitud, "zona": "pacientes",
    }
    if solicitud and solicitud.abierta:
        url, local = _enlace_telefono(request, solicitud)
        ctx.update(enlace=url, qr=segno.make(url, error="m").svg_inline(scale=6, border=2, dark="#2f3946", omitsize=True),
                   enlace_local=local, ip_local=_ip_local() if local else None,
                   puerto=request.get_port())
    if tipo != TipoDocumento.PLAN:
        registrar_acceso(request, paciente, "firma de documento")
    return render(request, "firmas/firmar.html", ctx)


@cualquier_rol
@require_POST
def solicitar(request, pk, tipo, objeto_id):
    """Crea el enlace de un solo uso para firmar con el teléfono y muestra su QR."""
    obj = _documento(request, pk, tipo, objeto_id)
    form = FirmanteForm(request.POST)
    destino = reverse("firmas:firmar", args=[pk, tipo, obj.pk])
    if not form.is_valid():
        for errores in form.errors.values():
            messages.error(request, " ".join(errores))
        return redirect(destino)
    # Solo un enlace abierto por documento: los anteriores se cancelan.
    SolicitudFirma.objects.filter(tipo=tipo, objeto_id=obj.pk, firma__isnull=True, cancelada=False).update(cancelada=True)
    s = SolicitudFirma.objects.create(paciente=obj.paciente, tipo=tipo, objeto_id=obj.pk, creada_por=request.user,
                                      **form.cleaned_data)
    return redirect(f"{destino}?solicitud={s.pk}#telefono")


@cualquier_rol
@never_cache
def solicitud_estado(request, solicitud_id):
    s = get_object_or_404(SolicitudFirma, pk=solicitud_id)
    if not documentos.puede_firmar(request.user, s.tipo):
        raise PermissionDenied
    datos = {"estado": s.estado}
    if s.firma_id:
        obj = documentos.obtener(s.tipo, s.objeto_id)
        datos["url"] = documentos.url_volver(s.tipo, obj, request.user)
    return JsonResponse(datos)


@cualquier_rol
@require_POST
def solicitud_cancelar(request, solicitud_id):
    s = get_object_or_404(SolicitudFirma, pk=solicitud_id)
    if not documentos.puede_firmar(request.user, s.tipo):
        raise PermissionDenied
    if s.abierta:
        s.cancelada = True
        s.save(update_fields=["cancelada"])
    return redirect("firmas:firmar", s.paciente_id, s.tipo, s.objeto_id)


@never_cache
def telefono(request, token):
    """Página que abre el teléfono al leer el QR. No pide usuario: el enlace es de un solo uso y caduca pronto."""
    s = SolicitudFirma.objects.select_related("creada_por", "paciente").filter(token=token).first()
    if s is None:
        return render(request, "firmas/telefono_aviso.html", {"titulo": "Enlace no válido",
                      "mensaje": "Este enlace no existe. Pide en la computadora un código nuevo."}, status=404)
    if s.estado == "firmada":
        return render(request, "firmas/telefono_aviso.html", {"titulo": "Firma guardada", "listo": True,
                      "mensaje": "La firma ya quedó registrada. Puedes devolver el teléfono."})
    if not s.abierta:
        return render(request, "firmas/telefono_aviso.html", {"titulo": "Enlace vencido",
                      "mensaje": "Este código ya no sirve (vence a los pocos minutos o se canceló). "
                                 "Pide en la computadora un código nuevo."}, status=410)
    obj = documentos.obtener(s.tipo, s.objeto_id)
    error = None
    if request.method == "POST":
        datos = {"trazo": request.POST.get("trazo", ""), "firmante": s.firmante, "calidad": s.calidad,
                 "cedula_firmante": s.cedula_firmante}
        try:
            with transaction.atomic():
                bloqueada = SolicitudFirma.objects.select_for_update().get(pk=s.pk)
                if not bloqueada.abierta:
                    raise ValidationError("Este código ya no sirve. Pide uno nuevo en la computadora.")
                firma = servicio.registrar(request, s.tipo, obj, datos, s.creada_por, Firma.Medio.TELEFONO)
                bloqueada.firma = firma
                bloqueada.save(update_fields=["firma"])
        except ValidationError as e:
            error = " ".join(e.messages)
        else:
            return render(request, "firmas/telefono_aviso.html", {"titulo": "¡Listo, gracias!", "listo": True,
                          "mensaje": "La firma quedó registrada y ya aparece en la computadora. Puedes devolver el teléfono."})
    else:
        registrar_acceso_telefono(request, s)
    return render(request, "firmas/telefono.html", {
        "s": s, "obj": obj, "titulo": documentos.titulo_de(s.tipo, obj),
        "texto": documentos.texto_de(s.tipo, obj), "error": error,
    })


def registrar_acceso_telefono(request, s):
    from apps.cuentas.models import RegistroAcceso

    RegistroAcceso.objects.create(usuario=s.creada_por, paciente=s.paciente, vista="firma por teléfono",
                                  ip=request.META.get("REMOTE_ADDR") or None)


# ------------------------------------------------------------- consultar


@cualquier_rol
def firma_imagen(request, firma_id):
    firma = get_object_or_404(Firma, pk=firma_id)
    if not documentos.puede_firmar(request.user, firma.tipo):
        raise PermissionDenied
    r = HttpResponse(bytes(firma.imagen), content_type="image/png")
    r["Cache-Control"] = "private, max-age=3600"
    return r


@solo_odontologo
def firma_ver(request, firma_id):
    firma = get_object_or_404(Firma.objects.select_related("paciente", "recogida_por", "anulado_por"), pk=firma_id)
    return render(request, "firmas/firma.html", {
        "firma": firma, "paciente": firma.paciente, "vigente": firma.documento_vigente(),
        "volver": documentos.url_volver(firma.tipo, firma.objeto, request.user), "zona": "pacientes",
    })


@solo_odontologo
@require_POST
def firma_anular(request, firma_id):
    firma = get_object_or_404(Firma, pk=firma_id)
    return _anular(request, firma, documentos.url_volver(firma.tipo, firma.objeto, request.user))


@solo_odontologo
def documento_pdf(request, pk, tipo, objeto_id):
    if tipo == TipoDocumento.PLAN:
        return redirect("clinica:presupuesto", pk, objeto_id, "detallado")
    obj = documentos.obtener(tipo, objeto_id, pk)
    contenido = pdf.generar(tipo, obj, documentos.firma_vigente(tipo, obj))
    r = HttpResponse(contenido, content_type="application/pdf")
    nombre = slugify(f"{pdf.NOMBRES_PDF[tipo]}-{obj.pk}-{obj.paciente.nombre_completo}")
    r["Content-Disposition"] = f'inline; filename="{nombre}.pdf"'
    return r
