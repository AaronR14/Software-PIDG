"""Materiales de casa dental: se cobran al paciente y se restan en la liquidación."""

from datetime import timedelta
from decimal import Decimal

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from apps.caja.models import Pago
from apps.caja.views import _atajos_periodo
from apps.clinica.models import Evolucion, ItemPlan, MaterialCasaDental, PlanTratamiento, Prestacion
from apps.cuentas.models import Rol, Usuario
from apps.pacientes.consultas import anotar_saldo
from apps.pacientes.models import Paciente

D = Decimal


class MaterialesTests(TestCase):
    def setUp(self):
        self.odo = Usuario.objects.create_user("doc", password="x-clave-larga-1", rol=Rol.ODONTOLOGO,
                                               first_name="Carla", last_name="Ruiz", porcentaje_clinica=D("40"))
        self.odo2 = Usuario.objects.create_user("doc2", password="x-clave-larga-1", rol=Rol.ODONTOLOGO,
                                                first_name="Pedro", last_name="Lara", porcentaje_clinica=D("50"))
        self.rec = Usuario.objects.create_user("rec", password="x-clave-larga-1", rol=Rol.RECEPCION)
        self.pac = Paciente.objects.create(nombres="Ana", apellidos="Pérez", cedula="V-1")
        self.corona = Prestacion.objects.create(nombre="Corona", precio=D("300"))
        self.plan = PlanTratamiento.objects.create(paciente=self.pac, profesional=self.odo)
        self.item = ItemPlan.objects.create(plan=self.plan, prestacion=self.corona, diente=16)

    def url_plan(self):
        return reverse("clinica:plan", args=[self.pac.pk, self.plan.pk])

    def agregar(self, **datos):
        base = {"material-item": self.item.pk, "material-descripcion": "Corona de zirconio",
                "material-casa_dental": "Dental Caracas", "material-monto": "80",
                "material-fecha": timezone.localdate().isoformat(), "material-odontologo": self.odo.pk}
        base.update({f"material-{k}": v for k, v in datos.items()})
        return self.client.post(reverse("clinica:material_agregar", args=[self.pac.pk, self.plan.pk]), base)

    def test_odontologo_agrega_material_y_se_suma_al_tratamiento(self):
        self.client.force_login(self.odo)
        r = self.agregar()
        self.assertRedirects(r, self.url_plan() + "#tratamientos")
        m = MaterialCasaDental.objects.get()
        self.assertEqual((m.creado_por, m.porcentaje_clinica), (self.odo, D("40")))
        self.item.refresh_from_db()
        self.assertEqual(self.item.monto_materiales, D("80"))
        self.assertEqual(self.item.total, D("380"))
        self.assertEqual(self.plan.total, D("380"))
        pagina = self.client.get(self.url_plan()).content.decode()
        self.assertIn("Dental Caracas", pagina)
        self.assertIn("Tratamientos", pagina)
        self.assertNotIn("Prestaci", pagina)

    def test_material_se_cobra_al_paciente_y_anular_lo_quita(self):
        self.client.force_login(self.odo)
        self.agregar()
        evo = Evolucion.objects.create(paciente=self.pac, profesional=self.odo, texto="Corona")
        evo.marcar_items([self.item], self.odo)
        self.assertEqual(self.pac.saldo(), D("380"))
        self.assertEqual(anotar_saldo(Paciente.objects.filter(pk=self.pac.pk)).get().saldo_db, D("380"))
        m = MaterialCasaDental.objects.get()
        self.client.post(reverse("clinica:material_anular", args=[self.pac.pk, self.plan.pk, m.pk]),
                         {"motivo": "Se devolvió"})
        m.refresh_from_db()
        self.assertTrue(m.anulado)
        self.assertEqual(self.pac.saldo(), D("300"))

    def test_recepcion_no_agrega_materiales(self):
        self.client.force_login(self.rec)
        self.assertEqual(self.agregar().status_code, 403)

    def test_liquidacion_resta_el_material_antes_del_porcentaje(self):
        Pago.objects.create(paciente=self.pac, monto=D("380"), odontologo=self.odo)
        MaterialCasaDental.objects.create(item=self.item, descripcion="Zirconio", casa_dental="Dental Caracas",
                                          monto=D("80"), odontologo=self.odo)
        self.client.force_login(self.rec)
        r = self.client.get(reverse("caja:liquidacion"))
        f = r.context["filas"][0]
        self.assertEqual(f["cobrado"], D("380"))
        self.assertEqual(f["casa_dental"], D("80"))
        self.assertEqual(f["neto"], D("300"))
        self.assertEqual(f["clinica"], D("120.00"))  # 40 % de 300
        self.assertEqual(f["odontologo_parte"], D("180.00"))
        self.assertEqual(r.context["total"]["casa_dental"], D("80"))

        r = self.client.get(reverse("caja:liquidacion"), {"odontologo": self.odo.pk})
        self.assertEqual(len(r.context["detalle_materiales"]), 1)
        self.assertContains(r, "Dental Caracas")
        csv = self.client.get(reverse("caja:liquidacion"), {"formato": "csv"}).content.decode()
        self.assertIn("Casa dental;;Pérez, Ana;Carla Ruiz;Corona: Zirconio (Dental Caracas);;80,00;;40,00;-32,00;-48,00",
                      csv)

    def test_material_fuera_del_periodo_o_de_otro_odontologo(self):
        MaterialCasaDental.objects.create(item=self.item, descripcion="Viejo", casa_dental="X", monto=D("50"),
                                          odontologo=self.odo, fecha=timezone.localdate() - timedelta(days=60))
        MaterialCasaDental.objects.create(item=self.item, descripcion="Implante", casa_dental="Y", monto=D("100"),
                                          odontologo=self.odo2)
        self.client.force_login(self.odo)
        r = self.client.get(reverse("caja:liquidacion"))
        self.assertEqual(r.context["filas"], [])
        self.client.force_login(self.odo2)
        r = self.client.get(reverse("caja:liquidacion"))
        f = r.context["filas"][0]
        self.assertEqual((f["casa_dental"], f["clinica"], f["odontologo_parte"]), (D("100"), D("-50.00"), D("-50.00")))

    def test_atajos_de_semana(self):
        jueves = timezone.localdate().replace(year=2026, month=12, day=3)
        atajos = {n: (d, h) for n, d, h in _atajos_periodo(jueves)}
        self.assertEqual(atajos["Esta semana"], (jueves.replace(day=30, month=11), jueves))
        self.assertEqual(atajos["Semana pasada"], (jueves.replace(day=23, month=11), jueves.replace(day=29, month=11)))
        self.assertEqual(atajos["Mes pasado"], (jueves.replace(day=1, month=11), jueves.replace(day=30, month=11)))

    def test_presupuesto_pdf_con_material(self):
        MaterialCasaDental.objects.create(item=self.item, descripcion="Zirconio", casa_dental="Y", monto=D("80"),
                                          odontologo=self.odo)
        self.client.force_login(self.odo)
        r = self.client.get(reverse("clinica:presupuesto", args=[self.pac.pk, self.plan.pk, "detallado"]))
        self.assertEqual(r.status_code, 200)
