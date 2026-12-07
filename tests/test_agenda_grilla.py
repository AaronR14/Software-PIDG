"""Agenda de la semana en cuadrícula por horas."""

from datetime import datetime, time, timedelta

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from apps.agenda.models import Cita, EstadoCita
from apps.cuentas.models import Rol, Usuario
from apps.pacientes.models import Paciente


class GrillaTests(TestCase):
    def setUp(self):
        self.a = Usuario.objects.create_user("a", password="x-clave-larga-1", rol=Rol.ODONTOLOGO, first_name="Ana")
        self.b = Usuario.objects.create_user("b", password="x-clave-larga-1", rol=Rol.ODONTOLOGO, first_name="Beto")
        self.pac = Paciente.objects.create(nombres="Rosa", apellidos="Díaz")
        hoy = timezone.localdate()
        self.lunes = hoy - timedelta(days=hoy.weekday())
        self.client.force_login(self.a)

    def cita(self, h, m, dur, prof, estado=EstadoCita.AGENDADA):
        ini = timezone.make_aware(datetime.combine(self.lunes, time(h, m)))
        return Cita.objects.create(paciente=self.pac, profesional=prof, inicio=ini, fin=ini + timedelta(minutes=dur),
                                   estado=estado)

    def semana(self):
        r = self.client.get(reverse("agenda:semana"), {"fecha": self.lunes.isoformat()})
        self.assertEqual(r.status_code, 200)
        return r

    def test_citas_que_se_cruzan_van_lado_a_lado(self):
        c1 = self.cita(9, 0, 60, self.a)
        c2 = self.cita(9, 30, 30, self.b)
        c3 = self.cita(11, 0, 30, self.a)
        r = self.semana()
        lunes = r.context["dias"][0]["en_grilla"]
        por_id = {c.pk: c for c in lunes}
        self.assertEqual((por_id[c1.pk].carril, por_id[c1.pk].carriles), (0, 2))
        self.assertEqual((por_id[c2.pk].carril, por_id[c2.pk].carriles), (1, 2))
        self.assertEqual((por_id[c3.pk].carril, por_id[c3.pk].carriles), (0, 1))
        self.assertEqual(por_id[c1.pk].g_top, 60)  # la cuadrícula empieza a las 8:00
        self.assertEqual(por_id[c1.pk].g_alto, 60)
        self.assertContains(r, "--carril: 1; --carriles: 2")

    def test_la_cuadricula_se_estira_con_citas_temprano_o_tarde(self):
        self.cita(7, 15, 30, self.a)
        self.cita(19, 0, 60, self.a)
        filas = self.semana().context["grilla"]["filas"]
        self.assertEqual(filas[0]["hora"], time(7, 0))
        self.assertEqual(filas[-1]["hora"], time(19, 30))

    def test_canceladas_no_ocupan_lugar_pero_se_cuentan(self):
        self.cita(9, 0, 30, self.a, EstadoCita.CANCELADA)
        r = self.semana()
        self.assertEqual(r.context["dias"][0]["en_grilla"], [])
        self.assertContains(r, "1 cancelada")

    def test_cada_odontologo_tiene_su_color_y_se_puede_filtrar(self):
        self.cita(9, 0, 30, self.a)
        self.cita(10, 0, 30, self.b)
        r = self.semana()
        self.assertContains(r, 'class="leyenda-odontologos"')
        self.assertContains(r, "color-0")
        self.assertContains(r, "color-1")
        self.assertContains(r, f"profesional={self.b.pk}")

    def test_hueco_libre_abre_nueva_cita_con_fecha_y_hora(self):
        r = self.semana()
        self.assertContains(r, f"?fecha={self.lunes.isoformat()}&amp;hora=14:30")
        r = self.client.get(reverse("agenda:nueva"), {"fecha": self.lunes.isoformat(), "hora": "14:30"})
        self.assertEqual(r.context["form"].initial["hora"], time(14, 30))

    def test_la_cita_abierta_conserva_sus_botones(self):
        self.cita(9, 0, 30, self.a)
        r = self.semana()
        self.assertContains(r, reverse("agenda:estado", args=[Cita.objects.first().pk]))
