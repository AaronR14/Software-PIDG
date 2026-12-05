import smtplib
from datetime import timedelta
from unittest import mock

from django.core import mail
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from apps.agenda import correo
from apps.agenda.models import Cita, EstadoCita
from apps.cuentas.models import Rol, Usuario
from apps.pacientes.models import Paciente

DIA = (timezone.localdate() + timedelta(days=7)).isoformat()
CONFIG = dict(CORREO_USUARIO="consultorio.pidg@gmail.com", CORREO_CLAVE="abcdabcdabcdabcd",
              DEFAULT_FROM_EMAIL="Palacios Iucci Dental Group <consultorio.pidg@gmail.com>",
              CONSULTORIO_DIRECCION="Av. Bolívar Norte, Valencia", CONSULTORIO_TELEFONO="0241-555 1234")


@override_settings(**CONFIG)
class CorreoCitasTests(TestCase):
    def setUp(self):
        self.rec = Usuario.objects.create_user("rec", password="x-clave-larga-1", rol=Rol.RECEPCION)
        self.odo = Usuario.objects.create_user("doc", password="x-clave-larga-1", rol=Rol.ODONTOLOGO,
                                               first_name="Carla", last_name="Ruiz")
        self.otro = Usuario.objects.create_user("doc2", password="x-clave-larga-1", rol=Rol.ODONTOLOGO,
                                                first_name="Pedro", last_name="Lara")
        self.ana = Paciente.objects.create(nombres="Ana", apellidos="Pérez", cedula="V-1", email="ana@example.com")
        self.client.force_login(self.rec)

    def agendar(self, **datos):
        datos = {"paciente": self.ana.pk, "profesional": self.odo.pk, "fecha": DIA, "hora": "10:30",
                 "duracion": 30, "motivo": "Endodoncia 36", "enviar_correo": "on", **datos}
        return self.client.post(reverse("agenda:nueva"), datos, follow=True)

    def editar(self, cita, **datos):
        inicio = timezone.localtime(cita.inicio)
        datos = {"paciente": cita.paciente_id, "profesional": cita.profesional_id, "fecha": inicio.date().isoformat(),
                 "hora": inicio.strftime("%H:%M"), "duracion": 30, "motivo": cita.motivo, "estado": cita.estado,
                 "enviar_correo": "on" if cita.enviar_correo else "", **datos}
        return self.client.post(reverse("agenda:editar", args=[cita.pk]), datos, follow=True)

    def test_al_agendar_envia_correo_con_ics_y_botones(self):
        r = self.agendar()
        self.assertContains(r, "Se envió la cita por correo a ana@example.com")
        self.assertEqual(len(mail.outbox), 1)
        m = mail.outbox[0]
        self.assertEqual(m.to, ["ana@example.com"])
        self.assertEqual(m.reply_to, ["consultorio.pidg@gmail.com"])
        self.assertIn("Su cita en Palacios Iucci Dental Group", m.subject)
        self.assertIn("10:30 a. m.", m.subject)
        html = m.alternatives[0][0]
        self.assertIn("calendar.google.com/calendar/render", html)
        self.assertIn("outlook.live.com", html)
        self.assertIn("Carla Ruiz", html)
        self.assertIn("Av. Bolívar Norte", html)
        nombre, ics, tipo = m.attachments[0]
        self.assertEqual(nombre, "cita.ics")
        self.assertIn("method=PUBLISH", tipo)
        cita = Cita.objects.get()
        self.assertIn(f"UID:cita-{cita.pk}.consultorio.pidg@gmail.com", ics)
        self.assertIn("SEQUENCE:1", ics)
        self.assertIsNotNone(cita.correo_enviado_en)

    def test_sin_datos_clinicos(self):
        self.agendar()
        m = mail.outbox[0]
        todo = m.subject + m.body + m.alternatives[0][0] + m.attachments[0][1]
        self.assertNotIn("Endodoncia", todo)
        self.assertNotIn("V-1", todo)

    def test_casilla_desmarcada_no_envia(self):
        self.agendar(enviar_correo="")
        self.assertEqual(len(mail.outbox), 0)
        self.assertFalse(Cita.objects.get().enviar_correo)

    def test_paciente_sin_correo_avisa(self):
        self.ana.email = ""
        self.ana.save()
        r = self.agendar()
        self.assertContains(r, "no tiene correo registrado")
        self.assertEqual(len(mail.outbox), 0)

    def test_reprogramar_envia_cambio_con_misma_cita_en_el_calendario(self):
        self.agendar()
        cita = Cita.objects.get()
        r = self.editar(cita, hora="15:00", profesional=self.otro.pk)
        self.assertContains(r, "Se envió el cambio de la cita")
        m = mail.outbox[1]
        self.assertIn("Su cita cambió", m.subject)
        self.assertIn("3:00 p. m.", m.subject)
        self.assertIn("10:30 a. m.", m.body)  # la hora anterior
        self.assertIn("Carla Ruiz", m.body)  # el odontólogo anterior
        ics = m.attachments[0][1]
        self.assertIn(f"UID:cita-{cita.pk}.consultorio.pidg@gmail.com", ics)
        self.assertIn("SEQUENCE:2", ics)

    def test_cambiar_solo_motivo_o_confirmar_no_envia(self):
        self.agendar()
        cita = Cita.objects.get()
        self.editar(cita, motivo="Otra cosa")
        self.client.post(reverse("agenda:estado", args=[cita.pk]), {"estado": EstadoCita.CONFIRMADA})
        self.assertEqual(len(mail.outbox), 1)

    def test_cancelar_envia_ics_que_la_quita(self):
        self.agendar()
        cita = Cita.objects.get()
        r = self.client.post(reverse("agenda:estado", args=[cita.pk]), {"estado": EstadoCita.CANCELADA}, follow=True)
        self.assertContains(r, "Se envió la cancelación")
        m = mail.outbox[1]
        self.assertIn("Cita cancelada", m.subject)
        nombre, ics, tipo = m.attachments[0]
        self.assertIn("method=CANCEL", tipo)
        self.assertIn("METHOD:CANCEL", ics)
        self.assertIn("STATUS:CANCELLED", ics)
        self.assertNotIn("calendar.google.com", m.alternatives[0][0])

    def test_reactivar_envia_de_nuevo(self):
        self.agendar()
        cita = Cita.objects.get()
        self.client.post(reverse("agenda:estado", args=[cita.pk]), {"estado": EstadoCita.CANCELADA})
        self.client.post(reverse("agenda:estado", args=[cita.pk]), {"estado": EstadoCita.AGENDADA})
        self.assertEqual(len(mail.outbox), 3)
        self.assertIn("Su cita en", mail.outbox[2].subject)

    def test_cancelar_sin_casilla_no_envia(self):
        self.agendar(enviar_correo="")
        cita = Cita.objects.get()
        self.client.post(reverse("agenda:estado", args=[cita.pk]), {"estado": EstadoCita.CANCELADA})
        self.assertEqual(len(mail.outbox), 0)

    def test_marcar_la_casilla_despues_envia(self):
        self.agendar(enviar_correo="")
        cita = Cita.objects.get()
        self.editar(cita, enviar_correo="on")
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn("Su cita en", mail.outbox[0].subject)

    def test_si_falla_la_cita_se_guarda_y_se_puede_reintentar(self):
        error = smtplib.SMTPAuthenticationError(535, b"bad")
        with mock.patch("django.core.mail.backends.locmem.EmailBackend.send_messages", side_effect=error):
            r = self.agendar()
        self.assertContains(r, "el correo no salió")
        cita = Cita.objects.get()
        self.assertIn("contraseña de aplicación", cita.correo_error)
        self.editar(cita)  # guardar de nuevo, sin cambios, reintenta
        self.assertEqual(len(mail.outbox), 1)
        cita.refresh_from_db()
        self.assertEqual(cita.correo_error, "")

    def test_proxima_cita_desde_evolucion_envia_correo(self):
        self.client.force_login(self.odo)
        url = reverse("clinica:evoluciones", args=[self.ana.pk])
        r = self.client.get(url)
        self.assertContains(r, "Se envía a ana@example.com")
        self.client.post(url, {
            "fecha": "2026-12-04T10:00", "texto": "Sesión", "proxima-agendar": "on",
            "proxima-profesional": self.odo.pk, "proxima-fecha": DIA, "proxima-hora": "09:00",
            "proxima-duracion": 45, "proxima-motivo": "", "proxima-enviar_correo": "on",
        })
        self.assertEqual(len(mail.outbox), 1)

    def test_pagina_de_prueba_solo_administrador(self):
        self.assertEqual(self.client.get(reverse("agenda:correo")).status_code, 403)
        admin = Usuario.objects.create_superuser("aaron", "a@example.com", "x-clave-larga-1")
        self.client.force_login(admin)
        r = self.client.post(reverse("agenda:correo"), {"destino": "aaron@example.com"}, follow=True)
        self.assertContains(r, "Correo de prueba enviado")
        self.assertEqual(mail.outbox[0].to, ["aaron@example.com"])

    def test_lineas_ics_cortas(self):
        self.agendar()
        for linea in mail.outbox[0].attachments[0][1].split("\r\n"):
            self.assertLessEqual(len(linea.encode()), 75)


class SinConfigurarTests(TestCase):
    def test_sin_configurar_no_hay_casilla_ni_correo(self):
        odo = Usuario.objects.create_user("doc", password="x-clave-larga-1", rol=Rol.ODONTOLOGO)
        ana = Paciente.objects.create(nombres="Ana", apellidos="Pérez", cedula="V-1", email="ana@example.com")
        self.client.force_login(odo)
        self.assertNotContains(self.client.get(reverse("agenda:nueva")), "enviar_correo")
        self.client.post(reverse("agenda:nueva"), {"paciente": ana.pk, "profesional": odo.pk, "fecha": DIA,
                                                   "hora": "10:30", "duracion": 30, "enviar_correo": "on"})
        self.assertEqual(Cita.objects.count(), 1)
        self.assertEqual(len(mail.outbox), 0)
        self.assertFalse(correo.configurado())
