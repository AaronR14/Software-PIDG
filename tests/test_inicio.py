from django.test import TestCase
from django.urls import reverse

from apps.cuentas.models import Rol, Usuario


class InicioYPestanasTests(TestCase):
    def setUp(self):
        self.rec = Usuario.objects.create_user("rec", password="x-clave-larga-1", rol=Rol.RECEPCION, first_name="Carla")
        self.admin = Usuario.objects.create_superuser("jefe", "", "x-clave-larga-1", rol=Rol.ODONTOLOGO)

    def test_al_entrar_se_ve_la_agenda_de_la_semana(self):
        self.client.force_login(self.rec)
        r = self.client.get(reverse("inicio"))
        self.assertTemplateUsed(r, "agenda/semana.html")
        self.assertContains(r, "Hola, Carla")
        self.assertContains(r, 'class="actual" aria-current="page">Agenda de la semana<', html=False)

    def test_pestana_marcada_segun_la_zona(self):
        self.client.force_login(self.rec)
        casos = {
            reverse("agenda:dia"): "Citas de hoy",
            reverse("pacientes:lista"): "Pacientes",
            reverse("caja:dia"): "Caja del día",
        }
        for url, pestana in casos.items():
            r = self.client.get(url)
            self.assertContains(r, f'aria-current="page">{pestana}<', html=False)
        r = self.client.get(reverse("clinica:prestaciones"))
        self.assertNotContains(r, 'aria-current="page"')

    def test_menu_superior_segun_rol(self):
        self.client.force_login(self.rec)
        r = self.client.get(reverse("inicio"))
        self.assertContains(r, reverse("clinica:prestaciones"))
        self.assertNotContains(r, reverse("respaldo"))
        self.assertNotContains(r, reverse("admin:index"))
        self.client.force_login(self.admin)
        r = self.client.get(reverse("inicio"))
        for url in (reverse("respaldo"), reverse("admin:index"), reverse("agenda:google")):
            self.assertContains(r, url)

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
