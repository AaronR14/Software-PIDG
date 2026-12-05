import smtplib
from datetime import timedelta
from unittest import mock

from django.core import mail
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from apps.agenda.models import Cita, EstadoCita
from apps.cuentas.models import Rol, Usuario
from apps.pacientes.models import Paciente

DIA = (timezone.localdate() + timedelta(days=7)).isoformat()
CONFIG = dict(CORREO_USUARIO="consultorio.pidg@gmail.com", CORREO_CLAVE="abcdabcdabcdabcd",
              DEFAULT_FROM_EMAIL="Palacios Iucci Dental Group <consultorio.pidg@gmail.com>",
              CONSULTORIO_DIRECCION="Av. Bolívar Norte, Valencia")


def ics_de(m):
    return next(c for c, tipo in m.alternatives if tipo.startswith("text/calendar"))


@override_settings(**CONFIG)
class CalendarioOdontologoTests(TestCase):
    def setUp(self):
        self.rec = Usuario.objects.create_user("rec", password="x-clave-larga-1", rol=Rol.RECEPCION)
        self.odo = Usuario.objects.create_user("doc", password="x-clave-larga-1", rol=Rol.ODONTOLOGO,
                                               first_name="Carla", last_name="Ruiz",
                                               correo_calendario="carla@gmail.com")
        self.otro = Usuario.objects.create_user("doc2", password="x-clave-larga-1", rol=Rol.ODONTOLOGO,
                                                first_name="Pedro", last_name="Lara",
                                                correo_calendario="pedro@icloud.com")
        self.ana = Paciente.objects.create(nombres="Ana", apellidos="Pérez", cedula="V-1")  # sin correo
        self.client.force_login(self.rec)

    def agendar(self, **datos):
        datos = {"paciente": self.ana.pk, "profesional": self.odo.pk, "fecha": DIA, "hora": "15:30",
                 "duracion": 30, "motivo": "Endodoncia 36", **datos}
        return self.client.post(reverse("agenda:nueva"), datos, follow=True)

    def editar(self, cita, **datos):
        inicio = timezone.localtime(cita.inicio)
        datos = {"paciente": cita.paciente_id, "profesional": cita.profesional_id, "fecha": inicio.date().isoformat(),
                 "hora": inicio.strftime("%H:%M"), "duracion": 30, "motivo": cita.motivo, "estado": cita.estado,
                 **datos}
        return self.client.post(reverse("agenda:editar", args=[cita.pk]), datos, follow=True)

    def test_al_agendar_llega_invitacion_al_odontologo(self):
        r = self.agendar()
        self.assertContains(r, "La cita se envió al calendario de Carla Ruiz")
        self.assertEqual(len(mail.outbox), 1)
        m = mail.outbox[0]
        self.assertEqual(m.to, ["carla@gmail.com"])
        self.assertIn("3:30 p. m.", m.subject)
        ics = ics_de(m)
        cita = Cita.objects.get()
        self.assertIn("METHOD:REQUEST", ics)
        self.assertIn(f"UID:cita-{cita.pk}-odontologo.consultorio.pidg@gmail.com", ics)
        self.assertIn("SUMMARY:Ana Pérez · Endodoncia 36", ics)
        self.assertIn("mailto:carla@gmail.com", ics)
        self.assertIn("SEQUENCE:1", ics)
        self.assertNotIn("V-1", ics + m.body)
        self.assertEqual(m.attachments[0][0], "invite.ics")
        self.assertEqual(cita.calendario_enviado_a, "carla@gmail.com")

    def test_mover_la_cita_actualiza_con_mismo_uid(self):
        self.agendar()
        cita = Cita.objects.get()
        self.editar(cita, hora="17:00")
        self.assertEqual(len(mail.outbox), 2)
        ics = ics_de(mail.outbox[1])
        self.assertIn("METHOD:REQUEST", ics)
        self.assertIn("SEQUENCE:2", ics)
        self.assertIn(f"UID:cita-{cita.pk}-odontologo", ics)

    def test_cambiar_motivo_actualiza_y_notas_no(self):
        self.agendar()
        cita = Cita.objects.get()
        self.editar(cita, notas="Trae radiografía")
        self.assertEqual(len(mail.outbox), 1)
        self.editar(cita, motivo="Control")
        self.assertEqual(len(mail.outbox), 2)

    def test_cambiar_de_odontologo_quita_y_agrega(self):
        self.agendar()
        cita = Cita.objects.get()
        r = self.editar(cita, profesional=self.otro.pk)
        self.assertContains(r, "Se quitó la cita del calendario de Carla Ruiz")
        self.assertContains(r, "La cita se envió al calendario de Pedro Lara")
        quitar, nueva = mail.outbox[1], mail.outbox[2]
        self.assertEqual(quitar.to, ["carla@gmail.com"])
        self.assertIn("METHOD:CANCEL", ics_de(quitar))
        self.assertEqual(nueva.to, ["pedro@icloud.com"])
        self.assertIn("METHOD:REQUEST", ics_de(nueva))
        cita.refresh_from_db()
        self.assertEqual(cita.calendario_enviado_a, "pedro@icloud.com")

    def test_cancelar_la_quita_y_confirmar_no_envia(self):
        self.agendar()
        cita = Cita.objects.get()
        self.client.post(reverse("agenda:estado", args=[cita.pk]), {"estado": EstadoCita.CONFIRMADA})
        self.assertEqual(len(mail.outbox), 1)
        self.client.post(reverse("agenda:estado", args=[cita.pk]), {"estado": EstadoCita.CANCELADA})
        self.assertEqual(len(mail.outbox), 2)
        self.assertIn("METHOD:CANCEL", ics_de(mail.outbox[1]))
        self.assertIn("STATUS:CANCELLED", ics_de(mail.outbox[1]))
        cita.refresh_from_db()
        self.assertEqual(cita.calendario_enviado_a, "")
        # Reactivarla la vuelve a poner.
        self.client.post(reverse("agenda:estado", args=[cita.pk]), {"estado": EstadoCita.AGENDADA})
        self.assertEqual(len(mail.outbox), 3)
        self.assertIn("METHOD:REQUEST", ics_de(mail.outbox[2]))

    def test_odontologo_apagado_o_sin_correo_no_recibe(self):
        self.odo.calendario_activo = False
        self.odo.save()
        self.agendar()
        self.otro.correo_calendario = ""
        self.otro.save()
        self.agendar(profesional=self.otro.pk, hora="09:00")
        self.assertEqual(len(mail.outbox), 0)

    @override_settings(CORREO_USUARIO="", CORREO_CLAVE="")
    def test_sin_correo_configurado_no_hace_nada(self):
        self.agendar()
        self.assertEqual(len(mail.outbox), 0)

    def test_si_falla_la_cita_se_guarda_y_reintenta(self):
        with mock.patch("django.core.mail.EmailMultiAlternatives.send", side_effect=smtplib.SMTPServerDisconnected("x")):
            r = self.agendar()
        self.assertContains(r, "no llegó al calendario de Carla Ruiz")
        cita = Cita.objects.get()
        self.assertTrue(cita.calendario_error)
        self.editar(cita)
        cita.refresh_from_db()
        self.assertEqual(cita.calendario_error, "")
        self.assertEqual(cita.calendario_enviado_a, "carla@gmail.com")

    def test_paciente_con_correo_recibe_el_suyo_aparte(self):
        self.ana.email = "ana@example.com"
        self.ana.save()
        self.agendar(enviar_correo="on")
        self.assertEqual(sorted(m.to[0] for m in mail.outbox), ["ana@example.com", "carla@gmail.com"])


@override_settings(**CONFIG)
class ConfigCalendariosTests(TestCase):
    def setUp(self):
        self.admin = Usuario.objects.create_superuser("aaron", password="x-clave-larga-1", rol=Rol.ODONTOLOGO)
        self.odo = Usuario.objects.create_user("doc", password="x-clave-larga-1", rol=Rol.ODONTOLOGO,
                                               first_name="Carla", last_name="Ruiz")
        self.client.force_login(self.admin)

    def test_guardar_probar_y_enviar_pendientes(self):
        url = reverse("agenda:correo")
        r = self.client.get(url)
        self.assertContains(r, "Calendario de cada odontólogo")
        r = self.client.post(url, {"accion": "calendarios", f"cal_{self.odo.pk}": "Carla@Gmail.com ",
                                   f"activo_{self.odo.pk}": "1", f"activo_{self.admin.pk}": "1"}, follow=True)
        self.assertContains(r, "Calendarios guardados")
        self.odo.refresh_from_db()
        self.assertEqual(self.odo.correo_calendario, "carla@gmail.com")

        r = self.client.post(url, {"accion": "probar_calendario", "odontologo": self.odo.pk}, follow=True)
        self.assertContains(r, "Prueba enviada a carla@gmail.com")
        self.assertIn("METHOD:REQUEST", ics_de(mail.outbox[0]))

        ana = Paciente.objects.create(nombres="Ana", apellidos="Pérez", cedula="V-1")
        inicio = timezone.now() + timedelta(days=2)
        Cita.objects.create(paciente=ana, profesional=self.odo, inicio=inicio, fin=inicio + timedelta(minutes=30))
        Cita.objects.create(paciente=ana, profesional=self.odo, inicio=inicio - timedelta(days=5),
                            fin=inicio - timedelta(days=5) + timedelta(minutes=30))  # pasada: no
        r = self.client.get(url)
        self.assertContains(r, "Enviar sus 1 próxima cita")
        r = self.client.post(url, {"accion": "enviar_pendientes", "odontologo": self.odo.pk}, follow=True)
        self.assertContains(r, "1 cita enviada al calendario de Carla Ruiz")
        self.assertEqual(len(mail.outbox), 2)

    def test_correo_invalido(self):
        r = self.client.post(reverse("agenda:correo"), {"accion": "calendarios", f"cal_{self.odo.pk}": "no-es-correo"},
                             follow=True)
        self.assertContains(r, "no es un correo válido")

    def test_recepcion_no_entra(self):
        rec = Usuario.objects.create_user("rec", password="x-clave-larga-1", rol=Rol.RECEPCION)
        self.client.force_login(rec)
        self.assertEqual(self.client.get(reverse("agenda:correo")).status_code, 403)
