from django.test import TestCase
from django.urls import reverse

from apps.cuentas.models import Rol, Usuario


class InicioYMenuTests(TestCase):
    def setUp(self):
        self.rec = Usuario.objects.create_user("rec", password="x-clave-larga-1", rol=Rol.RECEPCION, first_name="Carla")
        self.admin = Usuario.objects.create_superuser("jefe", "", "x-clave-larga-1", rol=Rol.ODONTOLOGO)

    def test_al_entrar_se_ve_la_agenda_de_la_semana(self):
        self.client.force_login(self.rec)
        r = self.client.get(reverse("inicio"))
        self.assertTemplateUsed(r, "agenda/semana.html")
        self.assertContains(r, "<strong>Carla</strong>", html=False)
        self.assertContains(r, 'class="actual" aria-current="page">', html=False)
        self.assertRegex(r.content.decode(), r'aria-current="page"><svg[^>]*>.*?</svg>Agenda<')

    def _marcada(self, r):
        import re
        return re.findall(r'aria-current="page"><svg[^>]*>.*?</svg>([^<]+)<', r.content.decode())

    def test_opcion_marcada_segun_la_zona(self):
        self.client.force_login(self.rec)
        casos = {
            reverse("agenda:dia"): "Citas de hoy",
            reverse("agenda:mes"): "Agenda",
            reverse("pacientes:lista"): "Pacientes",
            reverse("caja:dia"): "Caja del día",
            reverse("ayuda"): "Ayuda",
        }
        for url, opcion in casos.items():
            r = self.client.get(url)
            self.assertIn(opcion, self._marcada(r), url)
        self.client.force_login(self.admin)
        casos = {
            reverse("caja:dia"): "Cobros del día",
            reverse("caja:liquidacion"): "Pago a odontólogos",
            reverse("caja:porcentajes"): "Porcentajes",
            reverse("clinica:prestaciones"): "Precios",
            reverse("respaldo"): "Respaldo",
        }
        for url, opcion in casos.items():
            r = self.client.get(url)
            self.assertIn(opcion, self._marcada(r), url)

    def test_seccion_de_administracion_solo_para_el_administrador(self):
        odo = Usuario.objects.create_user("odo", password="x-clave-larga-1", rol=Rol.ODONTOLOGO)
        admin_urls = (reverse("caja:liquidacion"), reverse("caja:porcentajes"), reverse("clinica:prestaciones"),
                      reverse("respaldo"), reverse("agenda:correo"), reverse("admin:index"))
        for usuario in (self.rec, odo):
            self.client.force_login(usuario)
            r = self.client.get(reverse("inicio"))
            self.assertNotContains(r, "Administración del consultorio")
            for url in admin_urls:
                self.assertNotContains(r, f'href="{url}"', html=False)
            for url in (reverse("agenda:dia"), reverse("agenda:semana"), reverse("pacientes:lista"),
                        reverse("controles:lista"), reverse("ayuda")):
                self.assertContains(r, f'href="{url}"', html=False)
        # Recepción cobra y cierra la caja: la conserva en su menú. El odontólogo no la ve.
        self.client.force_login(self.rec)
        self.assertContains(self.client.get(reverse("inicio")), f'href="{reverse("caja:dia")}"', html=False)
        self.client.force_login(odo)
        self.assertNotContains(self.client.get(reverse("inicio")), f'href="{reverse("caja:dia")}"', html=False)

        self.client.force_login(self.admin)
        r = self.client.get(reverse("inicio"))
        self.assertContains(r, "Administración del consultorio")
        for url in admin_urls + (reverse("caja:dia"),):
            self.assertContains(r, f'href="{url}"', html=False)
        self.assertContains(r, "</svg>Software</a>", html=False)  # antes se llamaba «Administración»
        self.assertNotContains(r, ">Administración</a>", html=False)

    def test_secciones_plegables_con_la_actual_marcada(self):
        self.client.force_login(self.admin)
        r = self.client.get(reverse("caja:liquidacion"))
        self.assertContains(r, 'class="menu-plegar" id="menu-admin" aria-expanded="true" aria-controls="grupo-admin"', html=False)
        self.assertContains(r, 'class="menu-grupo con-actual" data-grupo="admin"', html=False)
        self.assertContains(r, 'class="menu-grupo" data-grupo="consultorio"', html=False)
        r = self.client.get(reverse("pacientes:lista"))
        self.assertContains(r, 'class="menu-grupo" data-grupo="admin"', html=False)
        self.assertContains(r, 'class="menu-grupo con-actual" data-grupo="consultorio"', html=False)
        # Lo guardado es por usuario.
        self.assertContains(r, f'menu-plegadas-{self.admin.pk}')
        # Recepción: su Caja del día está en Consultorio.
        self.client.force_login(self.rec)
        r = self.client.get(reverse("caja:dia"))
        self.assertContains(r, 'class="menu-grupo con-actual" data-grupo="consultorio"', html=False)

    def test_ayuda_con_numero_configurable(self):
        self.client.force_login(self.rec)
        r = self.client.get(reverse("ayuda"))
        self.assertContains(r, "Si algo no funciona")
        self.assertContains(r, 'href="tel:04123128017"', html=False)  # número de Aaron por defecto
        with self.settings(CONSULTORIO_SOPORTE_TELEFONO=""):
            self.assertContains(self.client.get(reverse("ayuda")), "Número por definir")
        with self.settings(CONSULTORIO_SOPORTE_TELEFONO="0414-555 1234"):
            from apps.cuentas import context_processors  # noqa: F401  (lee settings en cada pedido)
            r = self.client.get(reverse("ayuda"))
        self.assertContains(r, 'href="tel:04145551234"', html=False)
        self.assertContains(r, "0414-555 1234")

    def test_inicio_pide_sesion(self):
        r = self.client.get(reverse("inicio"))
        self.assertEqual(r.status_code, 302)

    def test_fechas_en_espanol_aunque_el_navegador_este_en_ingles(self):
        self.client.force_login(self.rec)
        r = self.client.get(reverse("agenda:dia") + "?fecha=2026-12-04", HTTP_ACCEPT_LANGUAGE="en-US,en;q=0.9")
        self.assertContains(r, "viernes 4 de diciembre")
        self.assertNotContains(r, "December")

    def test_estilos_con_version(self):
        self.client.force_login(self.rec)
        r = self.client.get(reverse("inicio"))
        self.assertRegex(r.content.decode(), r'css/app\.css\?v=[0-9a-f]{10}"')

    def test_todos_los_scripts_y_estilos_llevan_version(self):
        """Sin ?v= el navegador sigue usando el archivo viejo tras una actualización."""
        import re
        from pathlib import Path

        from django.conf import settings

        sin_version = []
        for plantilla in Path(settings.BASE_DIR, "templates").rglob("*.html"):
            for ref in re.findall(r"""\{% static '([^']+\.(?:js|css))' %\}([^"'\s>]*)""", plantilla.read_text(encoding="utf-8")):
                if not ref[1].startswith("?v="):
                    sin_version.append(f"{plantilla.name}: {ref[0]}")
        self.assertEqual(sin_version, [])


class FilasClicablesTests(TestCase):
    def test_fila_de_paciente_abre_su_ficha(self):
        from apps.pacientes.models import Paciente
        rec = Usuario.objects.create_user("rec2", password="x-clave-larga-1", rol=Rol.RECEPCION)
        p = Paciente.objects.create(nombres="Ana", apellidos="Pérez", cedula="V-1")
        self.client.force_login(rec)
        r = self.client.get(reverse("pacientes:lista"))
        self.assertContains(r, f'<tr data-href="{reverse("pacientes:detalle", args=[p.pk])}"', html=False)
        self.assertContains(r, "js/filas-enlace.js")


class FechasEnEspanolTests(TestCase):
    def test_formularios_cargan_el_script_de_fechas(self):
        rec = Usuario.objects.create_user("rec3", password="x-clave-larga-1", rol=Rol.RECEPCION)
        self.client.force_login(rec)
        r = self.client.get(reverse("agenda:nueva"))
        self.assertContains(r, "js/fechas.js")
        # El servidor sigue recibiendo aaaa-mm-dd y hh:mm (el script solo cambia lo que se ve).
        self.assertContains(r, 'type="date"')


class Hora12Tests(TestCase):
    def test_formatos(self):
        from datetime import datetime, time

        from django.template import Context, Template

        from apps.cuentas.formato import fecha_hora, hora12, rango_horas
        self.assertEqual(hora12(time(9, 30)), "9:30 a. m.")
        self.assertEqual(hora12(time(12, 0)), "12:00 p. m.")
        self.assertEqual(hora12(time(0, 5)), "12:05 a. m.")
        self.assertEqual(hora12(time(15, 0)), "3:00 p. m.")
        self.assertEqual(fecha_hora(datetime(2026, 12, 4, 14, 15)), "04/12/2026 2:15 p. m.")
        self.assertEqual(rango_horas(time(9, 0), time(9, 45)), "9:00–9:45 a. m.")
        self.assertEqual(rango_horas(time(11, 30), time(12, 15)), "11:30 a. m.–12:15 p. m.")
        t = Template('{{ h|hora }} · {{ d|fecha_hora:"D j/m" }}')
        self.assertEqual(t.render(Context({"h": time(16, 0), "d": datetime(2026, 12, 4, 8, 0)})), "4:00\u00a0p.\u00a0m. · vie 4/12 8:00\u00a0a.\u00a0m.")


class AgendaMesTests(TestCase):
    def test_mes_con_citas_por_dia(self):
        from datetime import datetime, timedelta

        from django.utils import timezone

        from apps.agenda.models import Cita, EstadoCita
        from apps.pacientes.models import Paciente
        odo = Usuario.objects.create_user("odo", password="x-clave-larga-1", rol=Rol.ODONTOLOGO)
        p = Paciente.objects.create(nombres="Ana", apellidos="Pérez", cedula="V-1")
        for h in (8, 9, 10, 11):
            ini = timezone.make_aware(datetime(2026, 12, 9, h))
            Cita.objects.create(paciente=p, profesional=odo, inicio=ini, fin=ini + timedelta(minutes=30))
        ini = timezone.make_aware(datetime(2026, 12, 10, 9))
        Cita.objects.create(paciente=p, profesional=odo, inicio=ini, fin=ini + timedelta(minutes=30),
                            estado=EstadoCita.CANCELADA)
        self.client.force_login(odo)
        r = self.client.get(reverse("agenda:mes") + "?fecha=2026-12-20")
        self.assertContains(r, "Diciembre de 2026")
        self.assertContains(r, "4 citas")  # el 9 de diciembre; la cancelada no cuenta
        self.assertContains(r, "y 1 más")
        self.assertContains(r, f'href="{reverse("agenda:dia")}?fecha=2026-12-09', html=False)
        self.assertContains(r, "Mes siguiente")
        # Desde la semana y el día se puede pasar al mes.
        self.assertContains(self.client.get(reverse("agenda:semana")), reverse("agenda:mes"))
        self.assertContains(self.client.get(reverse("agenda:dia")), reverse("agenda:mes"))
