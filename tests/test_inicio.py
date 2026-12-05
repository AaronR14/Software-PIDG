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
