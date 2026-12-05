from datetime import timedelta
from decimal import Decimal

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from apps.agenda.models import Cita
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
