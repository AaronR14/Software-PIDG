import smtplib
from datetime import datetime, time, timedelta
from io import StringIO
from unittest import mock

from django.core import mail
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from apps.agenda.models import Cita, EstadoCita
from apps.avisos import servicios
from apps.avisos.models import AvisoDiario, ConfigAvisos
from apps.controles.models import Control
from apps.cuentas.models import Rol, Usuario
from apps.pacientes.models import Paciente

CONFIG = dict(CORREO_USUARIO="consultorio.pidg@gmail.com", CORREO_CLAVE="abcdabcdabcdabcd",
              DEFAULT_FROM_EMAIL="Palacios Iucci Dental Group <consultorio.pidg@gmail.com>",
              CONSULTORIO_DIRECCION="Av. Bolívar Norte, Valencia", CONSULTORIO_TELEFONO="0241-555 1234")

HOY = timezone.localdate()
# Un miércoles fijo para que «mañana» nunca sea domingo, salvo donde se pide.
MIERCOLES = HOY + timedelta(days=(2 - HOY.weekday()) % 7)


def a_las(dia, hora, minuto=0):
    return timezone.make_aware(datetime.combine(dia, time(hora, minuto)))


@override_settings(**CONFIG)
class RecordatorioCitaTests(TestCase):
    def setUp(self):
        self.odo = Usuario.objects.create_user("doc", password="x-clave-larga-1", rol=Rol.ODONTOLOGO,
                                               first_name="Carla", last_name="Ruiz")
        self.ana = Paciente.objects.create(nombres="Ana", apellidos="Pérez", cedula="V-1", email="ana@example.com")
        self.luis = Paciente.objects.create(nombres="Luis", apellidos="Mora", cedula="V-2", email="")

    def cita(self, dia, hora=10, paciente=None, **kw):
        inicio = a_las(dia, hora)
        datos = dict(paciente=paciente or self.ana, profesional=self.odo, inicio=inicio,
                     fin=inicio + timedelta(minutes=30), motivo="Endodoncia 36", enviar_correo=True)
        datos.update(kw)
        return Cita.objects.create(**datos)

    def test_envia_las_de_manana_y_solo_una_vez(self):
        c = self.cita(MIERCOLES + timedelta(days=1))
        self.cita(MIERCOLES + timedelta(days=2))  # pasado mañana: todavía no
        self.assertEqual(servicios.enviar_recordatorios(MIERCOLES), (1, 0))
        self.assertEqual(len(mail.outbox), 1)
        m = mail.outbox[0]
        self.assertEqual(m.to, ["ana@example.com"])
        self.assertIn("Recordatorio: su cita es mañana, 10:00 a. m.", m.subject)
        html = m.alternatives[0][0]
        self.assertIn("Le recordamos que <strong>mañana</strong> tiene cita", html)
        self.assertNotIn("Endodoncia", html + m.body)  # nunca el motivo
        self.assertEqual(m.attachments[0][0], "cita.ics")
        c.refresh_from_db()
        self.assertEqual(c.recordatorio_correo_para, c.inicio)
        # Otra vuelta del reloj no lo repite.
        self.assertEqual(servicios.enviar_recordatorios(MIERCOLES), (0, 0))
        self.assertEqual(len(mail.outbox), 1)

    def test_no_recuerda_sin_casilla_sin_correo_cancelada_o_agendada_hoy(self):
        manana = MIERCOLES + timedelta(days=1)
        self.cita(manana, 9, enviar_correo=False)
        self.cita(manana, 10, paciente=self.luis)
        self.cita(manana, 11, estado=EstadoCita.CANCELADA)
        self.cita(manana, 12, correo_enviado_en=a_las(MIERCOLES, 8))  # se agendó hoy: ya tiene el correo
        self.assertEqual(list(servicios.citas_por_recordar(MIERCOLES)), [])

    def test_si_se_mueve_se_recuerda_de_nuevo(self):
        c = self.cita(MIERCOLES + timedelta(days=1))
        servicios.enviar_recordatorios(MIERCOLES)
        c.inicio += timedelta(days=1)
        c.fin += timedelta(days=1)
        c.save()
        jueves = MIERCOLES + timedelta(days=1)
        self.assertEqual(servicios.enviar_recordatorios(jueves), (1, 0))
        self.assertEqual(len(mail.outbox), 2)

    def test_sabado_recuerda_tambien_las_del_lunes(self):
        sabado = MIERCOLES + timedelta(days=3)
        self.assertEqual(sabado.weekday(), 5)
        self.cita(sabado + timedelta(days=2))  # lunes
        self.assertEqual(servicios.enviar_recordatorios(sabado), (1, 0))
        self.assertIn("el lunes", mail.outbox[0].subject)

    def test_sin_internet_se_reintenta_y_direccion_mala_no(self):
        c = self.cita(MIERCOLES + timedelta(days=1))
        with mock.patch("django.core.mail.EmailMultiAlternatives.send", side_effect=OSError("sin red")):
            self.assertEqual(servicios.enviar_recordatorios(MIERCOLES), (0, 1))
        c.refresh_from_db()
        self.assertIsNone(c.recordatorio_correo_para)
        self.assertIn("No se pudo enviar", c.recordatorio_correo_error)
        self.assertEqual(servicios.enviar_recordatorios(MIERCOLES), (1, 0))  # vuelve la red

        d = self.cita(MIERCOLES + timedelta(days=1), 15)
        error = smtplib.SMTPRecipientsRefused({"ana@example.com": (550, b"no existe")})
        with mock.patch("django.core.mail.EmailMultiAlternatives.send", side_effect=error):
            servicios.enviar_recordatorios(MIERCOLES)
        d.refresh_from_db()
        self.assertEqual(d.recordatorio_correo_para, d.inicio)
        self.assertIn("no es válida", d.recordatorio_correo_error)
        self.assertEqual(list(servicios.citas_por_recordar(MIERCOLES)), [])

    def test_revisar_espera_la_hora_y_respeta_el_interruptor(self):
        self.cita(MIERCOLES + timedelta(days=1))
        self.assertEqual(servicios.revisar(a_las(MIERCOLES, 6)), {})
        self.assertEqual(len(mail.outbox), 0)
        ConfigAvisos.objects.update_or_create(pk=1, defaults={"recordar_citas": False})
        servicios.revisar(a_las(MIERCOLES, 9))
        self.assertEqual(len(mail.outbox), 0)
        ConfigAvisos.objects.filter(pk=1).update(recordar_citas=True)
        servicios.revisar(a_las(MIERCOLES, 9))
        self.assertEqual(len(mail.outbox), 1)

    @override_settings(CORREO_USUARIO="", CORREO_CLAVE="")
    def test_sin_correo_configurado_no_hace_nada(self):
        self.cita(MIERCOLES + timedelta(days=1))
        self.assertEqual(servicios.revisar(a_las(MIERCOLES, 9)), {})
        self.assertEqual(len(mail.outbox), 0)


@override_settings(**CONFIG)
class ControlesDelDiaTests(TestCase):
    def setUp(self):
        self.odo = Usuario.objects.create_user("doc", password="x-clave-larga-1", rol=Rol.ODONTOLOGO,
                                               first_name="Carla", last_name="Ruiz")
        self.rec = Usuario.objects.create_user("rec", password="x-clave-larga-1", rol=Rol.RECEPCION)
        self.admin = Usuario.objects.create_superuser("aaron", password="x-clave-larga-1")
        self.pac = Paciente.objects.create(nombres="Ana", apellidos="Pérez", cedula="V-1", telefono="0414-1234567")
        self.otro = Paciente.objects.create(nombres="Luis", apellidos="Mora", cedula="V-2", telefono="0412-7654321")

    def control(self, dias, paciente=None, **kw):
        datos = {"paciente": paciente or self.pac, "fecha": HOY + timedelta(days=dias), "motivo": "Limpieza",
                 "profesional": self.odo, **kw}
        return Control.objects.create(**datos)

    def test_correo_de_controles_una_vez_al_dia(self):
        self.control(0)
        self.control(-10, paciente=self.otro, motivo="Control de la endodoncia del 36")
        self.control(5)  # todavía no
        ConfigAvisos.objects.update_or_create(pk=1, defaults={"correo_controles": "recepcion@example.com, aaron@example.com"})
        aviso = servicios.enviar_controles(HOY)
        self.assertIsNotNone(aviso.enviado_en)
        self.assertEqual(aviso.cantidad, 2)
        m = mail.outbox[0]
        self.assertEqual(m.to, ["recepcion@example.com", "aaron@example.com"])
        self.assertIn("1 hoy, 1 atrasado", m.subject)
        self.assertIn("Ana Pérez", m.body)
        self.assertIn("0414-1234567", m.body)
        self.assertIn("Control de la endodoncia del 36", m.alternatives[0][0])
        self.assertIsNone(servicios.enviar_controles(HOY))  # no se repite
        self.assertEqual(len(mail.outbox), 1)
        servicios.enviar_controles(HOY, forzar=True)  # botón «Enviar ahora»
        self.assertEqual(len(mail.outbox), 2)

    def test_sin_destino_o_sin_controles_no_envia(self):
        self.control(0)
        self.assertIsNone(servicios.enviar_controles(HOY))
        Control.objects.all().delete()
        ConfigAvisos.objects.update_or_create(pk=1, defaults={"correo_controles": "recepcion@example.com"})
        self.assertIsNone(servicios.enviar_controles(HOY))
        self.assertEqual(len(mail.outbox), 0)

    def test_si_falla_se_reintenta(self):
        self.control(0)
        ConfigAvisos.objects.update_or_create(pk=1, defaults={"correo_controles": "recepcion@example.com"})
        with mock.patch("django.core.mail.EmailMultiAlternatives.send", side_effect=OSError("sin red")):
            servicios.revisar(a_las(HOY, 9))
        aviso = AvisoDiario.objects.get()
        self.assertIsNone(aviso.enviado_en)
        self.assertIn("sin red", aviso.error)
        servicios.revisar(a_las(HOY, 9))
        aviso.refresh_from_db()
        self.assertIsNotNone(aviso.enviado_en)
        self.assertEqual(len(mail.outbox), 1)

    def test_aviso_en_pantalla_para_recepcion_y_se_oculta_hasta_manana(self):
        self.control(0)
        self.control(-4, paciente=self.otro)
        self.client.force_login(self.rec)
        r = self.client.get(reverse("inicio"))
        self.assertContains(r, "Hoy toca llamar a 1 paciente para su control")
        self.assertContains(r, "1 sigue atrasado")
        r = self.client.post(reverse("avisos:ocultar_controles"), {"siguiente": "/"}, follow=True)
        self.assertNotContains(r, "Hoy toca llamar")

    def test_aviso_no_sale_al_odontologo_ni_fuera_de_la_agenda(self):
        self.control(0)
        self.client.force_login(self.odo)
        self.assertNotContains(self.client.get(reverse("inicio")), "Hoy toca llamar")
        self.client.force_login(self.admin)
        self.assertContains(self.client.get(reverse("inicio")), "Hoy toca llamar")
        self.assertNotContains(self.client.get(reverse("pacientes:lista")), "Hoy toca llamar")

    def test_menu_correo_guarda_avisos(self):
        self.client.force_login(self.admin)
        r = self.client.post(reverse("agenda:correo"), {"accion": "avisos", "correo_controles": "Recepcion@Example.com",
                                                         "hora": "8"}, follow=True)
        self.assertContains(r, "Avisos automáticos guardados")
        c = ConfigAvisos.actual()
        self.assertEqual((c.correo_controles, c.hora, c.recordar_citas), ("recepcion@example.com", 8, False))
        r = self.client.post(reverse("agenda:correo"), {"accion": "avisos", "correo_controles": "no-es-correo",
                                                         "recordar_citas": "1", "hora": "7"}, follow=True)
        self.assertContains(r, "no es un correo válido")
        self.assertEqual(ConfigAvisos.actual().hora, 8)

    def test_comando(self):
        self.control(0)
        ConfigAvisos.objects.update_or_create(pk=1, defaults={"correo_controles": "recepcion@example.com"})
        salida = StringIO()
        call_command("enviar_avisos", "--ya", stdout=salida)
        self.assertIn("Lista de controles enviada a recepcion@example.com", salida.getvalue())
        self.assertIn("Recordatorios de cita enviados: 0", salida.getvalue())


@override_settings(**CONFIG)
class RecordarCitasTests(TestCase):
    def setUp(self):
        self.odo = Usuario.objects.create_user("doc", password="x-clave-larga-1", rol=Rol.ODONTOLOGO,
                                               first_name="Carla", last_name="Ruiz")
        self.rec = Usuario.objects.create_user("rec", password="x-clave-larga-1", rol=Rol.RECEPCION)
        self.ana = Paciente.objects.create(nombres="Ana", apellidos="Pérez", cedula="V-1", email="ana@example.com",
                                           telefono="0414-1234567")
        self.luis = Paciente.objects.create(nombres="Luis", apellidos="Mora", cedula="V-2", telefono="0412-7654321")
        self.client.force_login(self.rec)

    def cita(self, paciente, hora, dias=1, **kw):
        inicio = a_las(HOY + timedelta(days=dias), hora)
        return Cita.objects.create(paciente=paciente, profesional=self.odo, inicio=inicio,
                                   fin=inicio + timedelta(minutes=30), **kw)

    def test_lista_de_manana_con_whatsapp_y_estado_del_correo(self):
        if (HOY + timedelta(days=1)).weekday() == 6:
            self.skipTest("mañana es domingo")
        self.cita(self.ana, 9, enviar_correo=True)
        self.cita(self.luis, 10)
        self.cita(self.luis, 11, dias=3)  # no es de mañana
        r = self.client.get(reverse("agenda:recordar"))
        self.assertContains(r, "Ana Pérez")
        self.assertContains(r, "Luis Mora", count=1)
        self.assertContains(r, "Recordar por WhatsApp</button>", count=2)
        self.assertContains(r, "Sale a las 7:00")
        self.assertContains(r, "Sin correo")
        self.assertContains(r, "Faltan 2 citas por recordar")
        self.assertContains(r, 'title="Citas de mañana que nadie ha recordado">2<')

    def test_whatsapp_o_confirmar_la_quita_de_pendientes(self):
        if (HOY + timedelta(days=1)).weekday() == 6:
            self.skipTest("mañana es domingo")
        c = self.cita(self.luis, 10)
        self.client.post(reverse("agenda:recordatorio", args=[c.pk]))
        d = self.cita(self.ana, 9)
        self.client.post(reverse("agenda:estado", args=[d.pk]), {"estado": "confirmada"})
        self.assertEqual(servicios.sin_recordar().count(), 0)
        self.assertContains(self.client.get(reverse("agenda:recordar")), "Todas las citas ya están recordadas")

    def test_tarjeta_de_la_agenda_marca_la_que_falta_recordar(self):
        if (HOY + timedelta(days=1)).weekday() == 6:
            self.skipTest("mañana es domingo")
        self.cita(self.luis, 10)
        manana = (HOY + timedelta(days=1)).isoformat()
        r = self.client.get(reverse("agenda:semana") + f"?fecha={manana}")
        self.assertContains(r, 'title="Falta recordarle la cita"')
        self.assertContains(r, "Recordar por WhatsApp</button>")
