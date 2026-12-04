import json
from datetime import timedelta
from decimal import Decimal
from io import StringIO
from unittest import mock

from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from apps.agenda import google_calendar
from apps.agenda.models import Cita, EstadoCita
from apps.clinica.models import Evolucion, ItemPlan, PlanTratamiento, Prestacion
from apps.cuentas.models import Rol, Usuario
from apps.pacientes.models import Paciente

MANANA = (timezone.localdate() + timedelta(days=7)).isoformat()


class Base(TestCase):
    def setUp(self):
        self.odo = Usuario.objects.create_user("doc", password="x-clave-larga-1", rol=Rol.ODONTOLOGO,
                                               first_name="Carla", last_name="Ruiz")
        self.otro = Usuario.objects.create_user("doc2", password="x-clave-larga-1", rol=Rol.ODONTOLOGO,
                                                first_name="Pedro", last_name="Lara")
        self.pac = Paciente.objects.create(nombres="Ana", apellidos="Pérez", cedula="V-1")
        self.resina = Prestacion.objects.create(codigo="R1", nombre="Resina", precio=Decimal("40"))
        self.endo = Prestacion.objects.create(codigo="E1", nombre="Endodoncia", precio=Decimal("200"))
        self.plan = PlanTratamiento.objects.create(paciente=self.pac, nombre="Plan inicial", profesional=self.odo)
        self.client.force_login(self.odo)

    def item(self, prestacion, fase=1, **kw):
        return ItemPlan.objects.create(plan=self.plan, prestacion=prestacion, fase=fase, **kw)

    def url(self):
        return reverse("clinica:evoluciones", args=[self.pac.pk])

    def guardar(self, proxima=None, **datos):
        datos = {"fecha": "2026-12-04T10:00", "texto": "Sesión", **datos}
        if proxima is not None:
            datos.update({"proxima-agendar": "on", "proxima-profesional": self.odo.pk, "proxima-fecha": MANANA,
                          "proxima-hora": "09:00", "proxima-duracion": 45, "proxima-motivo": ""})
            datos.update({f"proxima-{k}": v for k, v in proxima.items()})
        with self.captureOnCommitCallbacks(execute=True):
            return self.client.post(self.url(), datos, follow=True)


class ProximaCitaTests(Base):
    def test_sin_marcar_agendar_no_crea_cita(self):
        r = self.guardar()
        self.assertEqual(Evolucion.objects.count(), 1)
        self.assertFalse(Cita.objects.exists())
        self.assertContains(r, "Evolución registrada")

    def test_la_pantalla_sugiere_lo_que_sigue_del_plan(self):
        self.item(self.resina, diente=16, caras="MO")
        self.item(self.resina, diente=26, caras="O")
        self.item(self.endo, fase=2, diente=36)
        r = self.client.get(self.url())
        self.assertContains(r, 'name="proxima-agendar"')
        self.assertContains(r, 'value="Resina 16MO, Resina 26O"')
        self.assertNotContains(r, 'name="proxima-fecha" required')  # oculto hasta marcar «Agendar»

    def test_agenda_la_proxima_cita_con_lo_que_queda_pendiente(self):
        hecho = self.item(self.resina, diente=16, caras="MO")
        self.item(self.endo, fase=2, diente=36)
        r = self.guardar(proxima={}, items=[hecho.pk])
        cita = Cita.objects.get()
        inicio = timezone.localtime(cita.inicio)
        self.assertEqual((cita.paciente, cita.profesional, cita.plan), (self.pac, self.odo, self.plan))
        self.assertEqual((inicio.date().isoformat(), inicio.strftime("%H:%M")), (MANANA, "09:00"))
        self.assertEqual(cita.fin - cita.inicio, timedelta(minutes=45))
        self.assertEqual(cita.motivo, "Endodoncia 36")
        self.assertEqual(cita.creado_por, self.odo)
        self.assertContains(r, "Próxima cita agendada")
        self.assertContains(r, "Ya tiene:")

    def test_motivo_escrito_y_otro_odontologo(self):
        self.guardar(proxima={"motivo": "Control", "profesional": self.otro.pk})
        cita = Cita.objects.get()
        self.assertEqual((cita.motivo, cita.profesional), ("Control", self.otro))

    def test_si_la_cita_tiene_errores_no_se_guarda_nada(self):
        r = self.guardar(proxima={"fecha": ""})
        self.assertEqual(r.status_code, 200)
        self.assertFalse(Evolucion.objects.exists())
        self.assertFalse(Cita.objects.exists())
        self.assertContains(r, "Sesión")  # el texto escrito no se pierde

    def test_choque_de_horario_avisa_y_se_puede_forzar(self):
        inicio = timezone.make_aware(timezone.datetime.fromisoformat(f"{MANANA}T09:00"))
        otro_pac = Paciente.objects.create(nombres="Luis", apellidos="Gómez", cedula="V-2")
        Cita.objects.create(paciente=otro_pac, profesional=self.odo, inicio=inicio, fin=inicio + timedelta(minutes=30))
        r = self.guardar(proxima={})
        self.assertContains(r, "ya tiene ese horario ocupado")
        self.assertFalse(Evolucion.objects.exists())
        self.guardar(proxima={"forzar": "on"})
        self.assertEqual(Cita.objects.filter(paciente=self.pac).count(), 1)

    def test_la_agenda_acepta_motivo_sugerido(self):
        r = self.client.get(reverse("agenda:nueva"), {"paciente": self.pac.pk, "motivo": "Control"})
        self.assertContains(r, 'value="Control"')


# ------------------------------------------------------------ Google Calendar


class Respuesta:
    def __init__(self, status_code, cuerpo=None):
        self.status_code, self._cuerpo, self.text = status_code, cuerpo or {}, json.dumps(cuerpo or {})

    def json(self):
        return self._cuerpo


class GoogleFalso:
    """Imita la API de eventos: guarda los eventos en un diccionario."""

    def __init__(self):
        self.eventos, self.llamadas, self.caido = {}, [], False

    def request(self, metodo, url, json=None, **kw):
        self.llamadas.append((metodo, url))
        if self.caido:
            raise ConnectionError("sin internet")
        evento_id = url.rsplit("/events", 1)[1].strip("/")
        if metodo == "GET":
            return Respuesta(200, {"items": []})
        if metodo == "PUT":
            if evento_id not in self.eventos:
                return Respuesta(404, {"error": {"message": "Not Found"}})
            self.eventos[evento_id] = json
            return Respuesta(200, json)
        if metodo == "POST":
            self.eventos[json["id"]] = json
            return Respuesta(200, json)
        if metodo == "DELETE":
            return Respuesta(204) if self.eventos.pop(evento_id, None) else Respuesta(410)
        raise AssertionError(metodo)


CONECTADO = override_settings(GOOGLE_CALENDAR_ID="consultorio@gmail.com", GOOGLE_CALENDAR_CREDENCIALES="{}")


@CONECTADO
class GoogleCalendarTests(Base):
    def setUp(self):
        super().setUp()
        self.google = GoogleFalso()
        parche = mock.patch.object(google_calendar, "_sesion", return_value=self.google)
        parche.start()
        self.addCleanup(parche.stop)

    def test_la_proxima_cita_aparece_en_el_calendario(self):
        self.guardar(proxima={"motivo": "Endodoncia 36"})
        cita = Cita.objects.get()
        self.assertEqual(cita.google_estado, "ok")
        evento = self.google.eventos[cita.google_evento_id]
        self.assertEqual(evento["summary"], "Ana Pérez · Carla Ruiz")
        self.assertIn("Motivo: Endodoncia 36", evento["description"])
        self.assertEqual(evento["start"]["timeZone"], "America/Caracas")
        self.assertTrue(evento["start"]["dateTime"].startswith(f"{MANANA}T09:00"))
        self.assertEqual(evento["extendedProperties"]["private"]["pidg_cita"], str(cita.pk))
        self.assertIn("/calendars/consultorio%40gmail.com/events", self.google.llamadas[-1][1])

    def test_mover_cancelar_y_reactivar(self):
        self.guardar(proxima={})
        cita = Cita.objects.get()
        primer_id = cita.google_evento_id
        with self.captureOnCommitCallbacks(execute=True):
            self.client.post(reverse("agenda:editar", args=[cita.pk]), {
                "paciente": self.pac.pk, "profesional": self.otro.pk, "fecha": MANANA, "hora": "11:30",
                "duracion": 30, "motivo": "Control", "estado": EstadoCita.CONFIRMADA,
            })
        evento = self.google.eventos[primer_id]
        self.assertTrue(evento["start"]["dateTime"].startswith(f"{MANANA}T11:30"))
        self.assertEqual(evento["summary"], "Ana Pérez · Pedro Lara")
        self.assertEqual(len(self.google.eventos), 1)  # se movió, no se duplicó

        with self.captureOnCommitCallbacks(execute=True):
            self.client.post(reverse("agenda:estado", args=[cita.pk]), {"estado": EstadoCita.CANCELADA})
        self.assertEqual(self.google.eventos, {})
        cita.refresh_from_db()
        self.assertEqual((cita.google_estado, cita.google_evento_id), ("ok", ""))

        with self.captureOnCommitCallbacks(execute=True):
            self.client.post(reverse("agenda:estado", args=[cita.pk]), {"estado": EstadoCita.AGENDADA})
        cita.refresh_from_db()
        self.assertEqual(list(self.google.eventos), [cita.google_evento_id])
        self.assertNotEqual(cita.google_evento_id, primer_id)

    def test_si_google_falla_la_cita_se_guarda_igual_y_se_reintenta(self):
        self.google.caido = True
        r = self.guardar(proxima={})
        cita = Cita.objects.get()
        self.assertEqual(cita.google_estado, "error")
        self.assertIn("sin internet", cita.google_error)
        with mock.patch("django.contrib.messages.warning") as aviso:
            google_calendar.avisar_google(r.wsgi_request, cita)
        self.assertIn("no se pudo copiar a Google Calendar", aviso.call_args.args[1])

        self.google.caido = False
        call_command("sincronizar_google_calendar", stdout=StringIO())
        cita.refresh_from_db()
        self.assertEqual(cita.google_estado, "ok")
        self.assertIn(cita.google_evento_id, self.google.eventos)

    def test_enviar_recordatorio_no_toca_el_calendario(self):
        self.guardar(proxima={})
        n = len(self.google.llamadas)
        cita = Cita.objects.get()
        cita.recordatorio_enviado_en = timezone.now()
        with self.captureOnCommitCallbacks(execute=True):
            cita.save(update_fields=["recordatorio_enviado_en"])
        self.assertEqual(len(self.google.llamadas), n)

    @override_settings(GOOGLE_CALENDAR_DETALLE=False)
    def test_sin_detalle_no_envia_el_motivo(self):
        self.guardar(proxima={"motivo": "Endodoncia 36"})
        evento = next(iter(self.google.eventos.values()))
        self.assertNotIn("Endodoncia", evento["description"])

    def test_pagina_de_google_solo_para_el_administrador(self):
        self.assertEqual(self.client.get(reverse("agenda:google")).status_code, 403)
        admin = Usuario.objects.create_superuser("aaron", password="x-clave-larga-1", rol=Rol.ODONTOLOGO)
        self.client.force_login(admin)
        self.assertContains(self.client.get(reverse("agenda:google")), "consultorio@gmail.com")
        r = self.client.post(reverse("agenda:google"), {"accion": "probar"}, follow=True)
        self.assertContains(r, "Conexión correcta")


class SinGoogleTests(Base):
    def test_sin_configurar_no_llama_a_google(self):
        with mock.patch.object(google_calendar, "_sesion") as sesion:
            self.guardar(proxima={})
        sesion.assert_not_called()
        self.assertEqual(Cita.objects.get().google_estado, "")

    def test_credenciales_desde_archivo_o_texto(self):
        with override_settings(GOOGLE_CALENDAR_CREDENCIALES='{"client_email": "robot@x.iam.gserviceaccount.com"}'):
            self.assertEqual(google_calendar.correo_cuenta_servicio(), "robot@x.iam.gserviceaccount.com")
        with override_settings(GOOGLE_CALENDAR_CREDENCIALES="/no/existe.json"):
            with self.assertRaisesMessage(google_calendar.ErrorGoogle, "No se encuentra"):
                google_calendar._datos_credenciales()

    def test_la_pagina_explica_como_conectar(self):
        admin = Usuario.objects.create_superuser("aaron", password="x-clave-larga-1", rol=Rol.ODONTOLOGO)
        self.client.force_login(admin)
        self.assertContains(self.client.get(reverse("agenda:google")), "No está conectado")
