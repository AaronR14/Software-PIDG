from datetime import datetime, timedelta
from decimal import Decimal
from urllib.parse import parse_qs, urlparse

from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from apps.agenda.models import Cita, EstadoCita
from apps.agenda.whatsapp import enlace_recordatorio, normalizar_telefono
from apps.caja.models import Pago
from apps.clinica.models import Antecedentes, EstadoItem, ItemPlan, PlanTratamiento, Prestacion
from apps.cuentas.models import Rol, Usuario
from apps.pacientes.consultas import anotar_saldo
from apps.pacientes.models import Paciente


def a_las(dias, hora, minuto=0):
    d = timezone.localdate() + timedelta(days=dias)
    return timezone.make_aware(datetime(d.year, d.month, d.day, hora, minuto))


class Base(TestCase):
    def setUp(self):
        self.odo = Usuario.objects.create_user("doc", password="x-clave-larga-1", rol=Rol.ODONTOLOGO)
        self.rec = Usuario.objects.create_user("rec", password="x-clave-larga-1", rol=Rol.RECEPCION)
        self.ana = Paciente.objects.create(
            nombres="Ana María", apellidos="Pérez", cedula="V-12345678", telefono="0414-123 4567",
        )
        Antecedentes.objects.create(paciente=self.ana, datos={"alergias": "Penicilina"})
        self.luis = Paciente.objects.create(nombres="Luis", apellidos="Gómez", cedula="V-9876543",
                                            telefono="+58 412 7654321")
        self.client.force_login(self.rec)


class BusquedaPacientesTests(Base):
    def buscar(self, q, **extra):
        r = self.client.get(reverse("pacientes:lista"), {"q": q, **extra})
        self.assertEqual(r.status_code, 200)
        return [p.pk for p in r.context["pagina"]]

    def test_por_nombre_y_apellido(self):
        self.assertEqual(self.buscar("ana pérez"), [self.ana.pk])
        self.assertEqual(self.buscar("gom"), [self.luis.pk])
        self.assertEqual(self.buscar("GOMEZ"), [self.luis.pk])
        self.assertEqual(self.buscar("maria perez"), [self.ana.pk])
        self.assertEqual(self.buscar("a.b(c"), [])  # caracteres especiales no rompen la búsqueda

    def test_por_cedula_sin_formato(self):
        self.assertEqual(self.buscar("12.345.678"), [self.ana.pk])
        self.assertEqual(self.buscar("V-9876543"), [self.luis.pk])

    def test_por_telefono_con_o_sin_formato(self):
        self.assertEqual(self.buscar("04141234567"), [self.ana.pk])
        self.assertEqual(self.buscar("412-765"), [self.luis.pk])
        self.assertEqual(self.buscar("04127654321"), [self.luis.pk])  # guardado con +58

    def test_sin_resultados(self):
        r = self.client.get(reverse("pacientes:lista"), {"q": "zzz"})
        self.assertContains(r, "Ningún paciente coincide")


class SaldoPacientesTests(Base):
    def setUp(self):
        super().setUp()
        resina = Prestacion.objects.create(nombre="Resina", precio=Decimal("40"))
        plan = PlanTratamiento.objects.create(paciente=self.ana)
        ItemPlan.objects.create(plan=plan, prestacion=resina, diente=16, estado=EstadoItem.REALIZADO, cantidad=2,
                                descuento=Decimal("5"))
        ItemPlan.objects.create(plan=plan, prestacion=resina, diente=17)  # pendiente: no cuenta
        anulado = ItemPlan.objects.create(plan=plan, prestacion=resina, diente=18, estado=EstadoItem.REALIZADO)
        anulado.anular(self.odo, "Error")
        Pago.objects.create(paciente=self.ana, monto=Decimal("25"))
        Pago.objects.create(paciente=self.ana, monto=Decimal("100")).anular(self.rec, "Mal digitado")

    def test_anotacion_coincide_con_saldo_del_modelo(self):
        for p in anotar_saldo(Paciente.objects.all()):
            self.assertEqual(p.saldo_db, p.saldo(), p)
        self.assertEqual(Paciente.objects.get(pk=self.ana.pk).saldo(), Decimal("50"))

    def test_lista_muestra_saldo_y_filtra_deudores(self):
        r = self.client.get(reverse("pacientes:lista"))
        self.assertContains(r, "50,00")
        r = self.client.get(reverse("pacientes:lista"), {"deuda": "1"})
        self.assertEqual([p.pk for p in r.context["pagina"]], [self.ana.pk])

    def test_detalle_muestra_saldo(self):
        r = self.client.get(reverse("pacientes:detalle", args=[self.ana.pk]))
        self.assertContains(r, "50,00")
        self.assertContains(r, "pendiente")


class AltaPacientesTests(Base):
    def test_recepcion_no_ve_ni_edita_antecedentes(self):
        r = self.client.get(reverse("pacientes:editar", args=[self.ana.pk]))
        self.assertNotContains(r, "denticion")
        self.assertNotContains(reverse("pacientes:detalle", args=[self.ana.pk]) and
                               self.client.get(reverse("pacientes:detalle", args=[self.ana.pk])), "Penicilina")
        self.client.post(reverse("pacientes:editar", args=[self.ana.pk]), {
            "nombres": "Ana María", "apellidos": "Pérez", "cedula": "V-12345678", "telefono": "0414",
            "alergias": "Ninguna", "denticion": "temporal", "activo": "on",
        })
        self.ana.refresh_from_db()
        self.assertEqual(Antecedentes.vigentes_de(self.ana).datos["alergias"], "Penicilina")
        self.assertEqual(self.ana.telefono, "0414")
        self.assertEqual(self.ana.denticion, "")

    def test_odontologo_ve_antecedentes(self):
        from apps.cuentas.models import RegistroAcceso

        self.client.get(reverse("pacientes:detalle", args=[self.ana.pk]))
        self.assertFalse(RegistroAcceso.objects.exists())  # recepción no ve antecedentes: no se registra
        self.client.force_login(self.odo)
        self.assertContains(self.client.get(reverse("pacientes:detalle", args=[self.ana.pk])), "Penicilina")
        self.assertTrue(RegistroAcceso.objects.filter(usuario=self.odo, paciente=self.ana).exists())
        self.assertContains(self.client.get(reverse("pacientes:editar", args=[self.ana.pk])), "denticion")

    def test_alta_con_cedula_vacia(self):
        for nombre in ("Uno", "Dos"):
            r = self.client.post(reverse("pacientes:nuevo"), {"nombres": nombre, "apellidos": "Sin Cédula"})
            self.assertEqual(r.status_code, 302)
        nuevo = Paciente.objects.get(nombres="Uno")
        self.assertIsNone(nuevo.cedula)
        self.assertEqual(nuevo.creado_por, self.rec)

    def test_cedula_repetida(self):
        r = self.client.post(reverse("pacientes:nuevo"), {"nombres": "X", "apellidos": "Y", "cedula": "v-12345678"})
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.context["form"].errors.get("cedula"))


class WhatsappTests(TestCase):
    def test_normalizar_telefono(self):
        casos = {
            "0414-123 4567": "584141234567",
            "+58 414 123 4567": "584141234567",
            "0058 4141234567": "584141234567",
            "4141234567": "584141234567",
            "+1 (305) 555-0100": "13055550100",
            "": "",
            "sin número": "",
        }
        for entrada, esperado in casos.items():
            self.assertEqual(normalizar_telefono(entrada, "58"), esperado, entrada)

    @override_settings(CONSULTORIO_NOMBRE="Consultorio Dr. Aaron")
    def test_enlace_prellenado(self):
        p = Paciente.objects.create(nombres="Ana", apellidos="Pérez", telefono="0414-1234567")
        c = Cita.objects.create(paciente=p, inicio=a_las(1, 15, 30), fin=a_las(1, 16))
        url = urlparse(enlace_recordatorio(c))
        self.assertEqual((url.netloc, url.path), ("wa.me", "/584141234567"))
        texto = parse_qs(url.query)["text"][0]
        self.assertIn("Hola Ana", texto)
        self.assertIn("Consultorio Dr. Aaron", texto)
        self.assertIn("a las 3:30 p. m.", texto)

    def test_sin_telefono_no_hay_enlace(self):
        p = Paciente.objects.create(nombres="Ana", apellidos="Pérez")
        c = Cita.objects.create(paciente=p, inicio=a_las(1, 9), fin=a_las(1, 10))
        self.assertEqual(enlace_recordatorio(c), "")


class AgendaTests(Base):
    def nueva(self, **datos):
        base = {"paciente": self.ana.pk, "profesional": self.odo.pk, "fecha": (timezone.localdate() + timedelta(days=1)).isoformat(),
                "hora": "09:00", "duracion": "30", "motivo": "Control"}
        base.update(datos)
        return self.client.post(reverse("agenda:nueva"), base)

    def test_crear_cita(self):
        r = self.nueva()
        self.assertEqual(r.status_code, 302)
        c = Cita.objects.get()
        self.assertEqual(c.inicio, a_las(1, 9))
        self.assertEqual(c.fin, a_las(1, 9, 30))
        self.assertEqual(c.estado, EstadoCita.AGENDADA)
        self.assertEqual(c.creado_por, self.rec)
        self.assertEqual(c.profesional, self.odo)

    def test_odontologo_es_obligatorio(self):
        r = self.nueva(profesional="")
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.context["form"].errors.get("profesional"))
        self.assertFalse(Cita.objects.exists())

    def test_misma_hora_con_otro_odontologo_no_choca(self):
        otra = Usuario.objects.create_user("doc2", password="x-clave-larga-1", rol=Rol.ODONTOLOGO)
        self.nueva()
        self.assertEqual(self.nueva(paciente=self.luis.pk, profesional=otra.pk).status_code, 302)
        self.assertEqual(Cita.objects.count(), 2)

    def test_filtro_por_odontologo(self):
        otra = Usuario.objects.create_user("doc2", password="x-clave-larga-1", rol=Rol.ODONTOLOGO,
                                           first_name="Carla", last_name="Ruiz")
        Cita.objects.create(paciente=self.ana, profesional=self.odo, inicio=a_las(0, 9), fin=a_las(0, 10))
        Cita.objects.create(paciente=self.luis, profesional=otra, inicio=a_las(0, 9), fin=a_las(0, 10))
        url = reverse("agenda:semana")
        # Recepción ve a todos por defecto.
        r = self.client.get(url)
        self.assertContains(r, "Ana María Pérez")
        self.assertContains(r, "Luis Gómez")
        r = self.client.get(url, {"profesional": otra.pk})
        self.assertNotContains(r, "Ana María Pérez")
        self.assertContains(r, "Luis Gómez")
        # Un odontólogo también ve a todos por defecto y puede filtrar la suya.
        self.client.force_login(otra)
        r = self.client.get(reverse("agenda:dia"))
        self.assertContains(r, "Ana María Pérez")
        self.assertContains(r, "Luis Gómez")
        r = self.client.get(reverse("agenda:dia"), {"profesional": otra.pk})
        self.assertNotContains(r, "Ana María Pérez")
        self.assertContains(r, "Luis Gómez")

    def test_agenda_filtrada_avisa_citas_de_otros(self):
        """Una cita agendada a nombre de un colega no se ve en la agenda propia: se avisa y se enlaza."""
        otra = Usuario.objects.create_user("doc2", password="x-clave-larga-1", rol=Rol.ODONTOLOGO)
        Cita.objects.create(paciente=self.luis, profesional=otra, inicio=a_las(0, 9), fin=a_las(0, 10))
        Cita.objects.create(paciente=self.ana, profesional=otra, inicio=a_las(0, 11), fin=a_las(0, 12),
                            estado=EstadoCita.CANCELADA)  # las canceladas no cuentan
        self.client.force_login(self.odo)
        for nombre in ("agenda:semana", "agenda:dia"):
            r = self.client.get(reverse(nombre), {"profesional": self.odo.pk})
            self.assertEqual(r.context["otras"], 1)
            self.assertContains(r, "1 cita de otros odontólogos")
            self.assertContains(r, "profesional=todos")
            self.assertNotContains(r, "Luis Gómez")
            # Viendo a todos (lo que sale por defecto) no hace falta el aviso.
            r = self.client.get(reverse(nombre))
            self.assertEqual(r.context["otras"], 0)
            self.assertContains(r, "Luis Gómez")

    def test_nueva_cita_de_odontologo_se_asigna_a_si_mismo(self):
        self.client.force_login(self.odo)
        r = self.client.get(reverse("agenda:nueva"))
        self.assertEqual(r.context["form"].initial["profesional"], self.odo)

    def test_cruce_de_horario_pide_confirmacion(self):
        self.nueva()
        r = self.nueva(paciente=self.luis.pk, hora="09:15")
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "ya tiene ese horario ocupado")
        self.assertEqual(Cita.objects.count(), 1)
        self.assertEqual(self.nueva(paciente=self.luis.pk, hora="09:15", forzar="on").status_code, 302)
        self.assertEqual(Cita.objects.count(), 2)
        # Justo después de la última no choca.
        self.assertEqual(self.nueva(paciente=self.luis.pk, hora="09:45").status_code, 302)

    def test_semana_muestra_citas_y_navega(self):
        Cita.objects.create(paciente=self.ana, inicio=a_las(0, 10), fin=a_las(0, 10, 30), motivo="Limpieza")
        r = self.client.get(reverse("agenda:semana"))
        self.assertContains(r, "Ana María Pérez")
        self.assertContains(r, "Limpieza")
        r = self.client.get(reverse("agenda:semana"), {"fecha": "2026-01-07"})
        self.assertEqual(r.context["lunes"].isoformat(), "2026-01-05")
        self.assertEqual(self.client.get(reverse("agenda:semana"), {"fecha": "basura"}).status_code, 200)
        self.assertContains(self.client.get(reverse("agenda:dia")), "Ana María Pérez")

    def test_cambiar_estado(self):
        futura = Cita.objects.create(paciente=self.ana, inicio=a_las(1, 10), fin=a_las(1, 11))
        url = reverse("agenda:estado", args=[futura.pk])
        self.client.post(url, {"estado": "confirmada"})
        futura.refresh_from_db()
        self.assertEqual(futura.estado, EstadoCita.CONFIRMADA)
        self.client.post(url, {"estado": "atendida"})  # aún no empieza
        futura.refresh_from_db()
        self.assertEqual(futura.estado, EstadoCita.CONFIRMADA)
        self.client.post(url, {"estado": "inventado"})
        futura.refresh_from_db()
        self.assertEqual(futura.estado, EstadoCita.CONFIRMADA)

        pasada = Cita.objects.create(paciente=self.ana, inicio=a_las(-1, 10), fin=a_las(-1, 11))
        for estado in ("no_asistio", "atendida"):
            self.client.post(reverse("agenda:estado", args=[pasada.pk]), {"estado": estado})
            pasada.refresh_from_db()
            self.assertEqual(pasada.estado, estado)

    def test_estado_solo_por_post(self):
        c = Cita.objects.create(paciente=self.ana, inicio=a_las(1, 10), fin=a_las(1, 11))
        self.assertEqual(self.client.get(reverse("agenda:estado", args=[c.pk])).status_code, 405)

    def test_recordatorio_marca_y_redirige_a_whatsapp(self):
        c = Cita.objects.create(paciente=self.ana, inicio=a_las(1, 10), fin=a_las(1, 11))
        r = self.client.post(reverse("agenda:recordatorio", args=[c.pk]))
        self.assertEqual(r.status_code, 302)
        self.assertTrue(r["Location"].startswith("https://wa.me/584141234567?text="))
        c.refresh_from_db()
        self.assertIsNotNone(c.recordatorio_enviado_en)

    def test_mover_cita_reinicia_recordatorio(self):
        c = Cita.objects.create(paciente=self.ana, inicio=a_las(1, 10), fin=a_las(1, 11),
                                recordatorio_enviado_en=timezone.now())
        r = self.client.post(reverse("agenda:editar", args=[c.pk]), {
            "paciente": self.ana.pk, "profesional": self.odo.pk,
            "fecha": (timezone.localdate() + timedelta(days=2)).isoformat(),
            "hora": "11:00", "duracion": "60", "estado": "agendada",
        })
        self.assertEqual(r.status_code, 302)
        c.refresh_from_db()
        self.assertEqual(c.inicio, a_las(2, 11))
        self.assertIsNone(c.recordatorio_enviado_en)

    def test_redireccion_externa_ignorada(self):
        c = Cita.objects.create(paciente=self.ana, inicio=a_las(1, 10), fin=a_las(1, 11))
        r = self.client.post(reverse("agenda:estado", args=[c.pk]),
                             {"estado": "confirmada", "siguiente": "https://malo.example/"})
        self.assertTrue(r["Location"].startswith(reverse("agenda:semana")))
