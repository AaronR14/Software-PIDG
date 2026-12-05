"""Órdenes de laboratorio: creación, estados, PDF, lista y resta en la liquidación."""

from datetime import date, datetime, time, timedelta
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from apps.agenda.models import Cita
from apps.caja.liquidacion import laboratorio_del_periodo, liquidar
from apps.caja.models import Pago
from apps.clinica.models import ItemPlan, PlanTratamiento, Prestacion
from apps.cuentas.models import Rol, Usuario
from apps.laboratorio import pdf
from apps.laboratorio.models import Estado, Laboratorio, OrdenLaboratorio, normalizar_dientes
from apps.pacientes.models import Paciente

D = Decimal


class Base(TestCase):
    def setUp(self):
        self.odo = Usuario.objects.create_user("doc", password="x-clave-larga-1", rol=Rol.ODONTOLOGO,
                                               first_name="Carla", last_name="Ruiz", porcentaje_clinica=D("40"),
                                               cov="1234")
        self.rec = Usuario.objects.create_user("rec", password="x-clave-larga-1", rol=Rol.RECEPCION)
        self.pac = Paciente.objects.create(nombres="Ana", apellidos="Pérez", cedula="V-1", sexo="F",
                                           fecha_nacimiento=date(1980, 1, 1))
        self.lab = Laboratorio.objects.create(nombre="Lab Dental Caracas", telefono="0212-555", dias_habituales=7)
        self.corona = Prestacion.objects.create(nombre="Corona de zirconio", precio=D("300"))
        self.plan = PlanTratamiento.objects.create(paciente=self.pac, profesional=self.odo)
        self.item = ItemPlan.objects.create(plan=self.plan, prestacion=self.corona, diente=16)
        self.hoy = timezone.localdate()

    def datos(self, **kw):
        d = {"laboratorio": self.lab.pk, "odontologo": self.odo.pk, "item_plan": "", "trabajo": "Corona de zirconio",
             "dientes": "16", "material": "Zirconio", "color": "A2", "adjuntos": ["impresion", "mordida"],
             "instrucciones": "Contacto proximal firme.\nMargen en hombro.", "fecha_orden": self.hoy.isoformat(),
             "entrega_fecha": (self.hoy + timedelta(days=7)).isoformat(), "entrega_hora": "14:30", "costo": "",
             "restar_en_liquidacion": "on"}
        d.update(kw)
        return d

    def orden(self, **kw):
        campos = {"paciente": self.pac, "odontologo": self.odo, "laboratorio": self.lab, "trabajo": "Corona",
                  "dientes": "16", "creado_por": self.odo}
        campos.update(kw)
        return OrdenLaboratorio.objects.create(**campos)


class CrearOrdenTests(Base):
    def test_odontologo_crea_orden_desde_la_ficha(self):
        self.client.force_login(self.odo)
        pagina = self.client.get(reverse("laboratorio:ordenes_paciente", args=[self.pac.pk])).content.decode()
        self.assertIn("Nueva orden", pagina)
        r = self.client.post(reverse("laboratorio:orden_nueva", args=[self.pac.pk]), self.datos(dientes="21 11, 11"))
        o = OrdenLaboratorio.objects.get()
        self.assertRedirects(r, reverse("laboratorio:orden", args=[o.pk]))
        self.assertEqual((o.dientes, o.estado, o.creado_por, o.adjuntos), ("21, 11", Estado.POR_ENVIAR, self.odo,
                                                                         ["impresion", "mordida"]))
        self.assertEqual(o.entrega_hora, time(14, 30))
        self.assertEqual(o.movimientos.count(), 1)
        pagina = self.client.get(reverse("laboratorio:orden", args=[o.pk])).content.decode()
        self.assertIn("2:30 p. m.", pagina)
        self.assertIn("Marcar enviada", pagina)

    def test_desde_tratamiento_del_plan_precarga_datos(self):
        self.client.force_login(self.odo)
        r = self.client.get(reverse("laboratorio:orden_nueva", args=[self.pac.pk]) + f"?item={self.item.pk}")
        form = r.context["form"]
        self.assertEqual(form.initial["trabajo"], "Corona de zirconio")
        self.assertEqual(form.initial["dientes"], "16")
        self.client.post(reverse("laboratorio:orden_nueva", args=[self.pac.pk]), self.datos(item_plan=self.item.pk))
        o = OrdenLaboratorio.objects.get()
        self.assertEqual(o.item_plan, self.item)
        plan = self.client.get(reverse("clinica:plan", args=[self.pac.pk, self.plan.pk])).content.decode()
        self.assertIn(f"Orden {o.numero}", plan)

    def test_dientes_invalidos(self):
        with self.assertRaises(ValidationError):
            normalizar_dientes("19")
        self.assertEqual(normalizar_dientes("55-54"), "55, 54")
        self.client.force_login(self.odo)
        r = self.client.post(reverse("laboratorio:orden_nueva", args=[self.pac.pk]), self.datos(dientes="99"))
        self.assertEqual(r.status_code, 200)
        self.assertFalse(OrdenLaboratorio.objects.exists())

    def test_recepcion_no_crea_pero_ve_lista_y_orden(self):
        o = self.orden()
        self.client.force_login(self.rec)
        self.assertEqual(self.client.get(reverse("laboratorio:orden_nueva", args=[self.pac.pk])).status_code, 403)
        self.assertEqual(self.client.get(reverse("laboratorio:ordenes_paciente", args=[self.pac.pk])).status_code, 403)
        self.assertContains(self.client.get(reverse("laboratorio:lista")), "Ana Pérez")
        pagina = self.client.get(reverse("laboratorio:orden", args=[o.pk]))
        self.assertContains(pagina, "Corona")
        self.assertNotContains(pagina, "Editar</a>")
        self.assertEqual(self.client.get(reverse("laboratorio:orden_pdf", args=[o.pk]))["Content-Type"],
                         "application/pdf")


class EstadosTests(Base):
    def test_flujo_completo_con_prueba(self):
        o = self.orden(entrega_fecha=self.hoy - timedelta(days=1))
        self.client.force_login(self.rec)
        url = reverse("laboratorio:orden_estado", args=[o.pk])
        self.client.post(url, {"estado": Estado.ENVIADA})
        o.refresh_from_db()
        self.assertEqual((o.estado, o.fecha_envio), (Estado.ENVIADA, self.hoy))
        self.assertTrue(o.atrasada)
        self.assertContains(self.client.get(reverse("laboratorio:lista")), "fila-atrasada")
        self.client.post(url, {"estado": Estado.PRUEBA, "nota": "Prueba de metal"})
        self.client.post(url, {"estado": Estado.ENVIADA})
        self.client.post(url, {"estado": Estado.RECIBIDA})
        o.refresh_from_db()
        self.assertEqual((o.estado, o.fecha_recibida), (Estado.RECIBIDA, self.hoy))
        self.client.post(url, {"estado": Estado.COLOCADA})
        o.refresh_from_db()
        self.assertEqual(o.estado, Estado.COLOCADA)
        self.assertEqual(o.movimientos.count(), 5)
        self.assertIn("Prueba de metal", list(o.movimientos.values_list("nota", flat=True)))

    def test_salto_no_permitido(self):
        o = self.orden()
        with self.assertRaises(ValidationError):
            o.cambiar_estado(Estado.COLOCADA, self.odo)

    def test_lista_pendientes_y_por_pagar(self):
        a = self.orden(trabajo="Corona A")
        b = self.orden(trabajo="Prótesis B", estado=Estado.COLOCADA, costo=D("50"))
        c = self.orden(trabajo="Placa C")
        c.anular(self.odo, "Error")
        self.client.force_login(self.rec)
        r = self.client.get(reverse("laboratorio:lista"))
        self.assertEqual(list(r.context["ordenes"]), [a])
        r = self.client.get(reverse("laboratorio:lista") + "?vista=por_pagar")
        self.assertEqual(list(r.context["ordenes"]), [b])
        self.assertEqual(r.context["deuda"], D("50"))
        self.client.post(reverse("laboratorio:orden_costo", args=[b.pk]),
                         {"costo": "50", "restar_en_liquidacion": "on", "pagada_laboratorio": self.hoy.isoformat()})
        r = self.client.get(reverse("laboratorio:lista") + "?vista=por_pagar")
        self.assertEqual(list(r.context["ordenes"]), [])

    def test_agenda_avisa_trabajo_que_no_ha_llegado(self):
        self.orden(estado=Estado.ENVIADA, entrega_fecha=self.hoy + timedelta(days=2))
        inicio = timezone.make_aware(datetime.combine(self.hoy, time(10)))
        Cita.objects.create(paciente=self.pac, profesional=self.odo, inicio=inicio, fin=inicio + timedelta(hours=1))
        self.client.force_login(self.rec)
        self.assertContains(self.client.get(reverse("agenda:dia")), "todavía no han llegado")


class LiquidacionTests(Base):
    def test_costo_se_resta_antes_del_porcentaje_al_llegar(self):
        Pago.objects.create(paciente=self.pac, odontologo=self.odo, monto=D("300"), medio="efectivo",
                            creado_por=self.rec)
        o = self.orden(costo=D("100"))
        self.assertEqual(o.porcentaje_clinica, D("40"))
        hoy = self.hoy
        self.assertFalse(laboratorio_del_periodo(hoy, hoy).exists())  # todavía no llega
        o.cambiar_estado(Estado.ENVIADA, self.odo)
        o.cambiar_estado(Estado.RECIBIDA, self.odo)
        filas, _, total = liquidar(Pago.objects.all(), [], laboratorio_del_periodo(hoy, hoy))
        f = filas[0]
        self.assertEqual(f["neto"], D("200"))
        self.assertEqual(f["clinica"], D("80"))  # 40% de 300 = 120, menos 40% de 100
        self.assertEqual(f["odontologo_parte"], D("120"))  # 180 - 60
        self.assertEqual(total["laboratorio"], D("100"))

        self.usuario_admin = Usuario.objects.create_superuser("admin", password="x-clave-larga-1")
        self.client.force_login(self.usuario_admin)
        r = self.client.get(reverse("caja:liquidacion") + f"?odontologo={self.odo.pk}")
        self.assertContains(r, "Trabajos de laboratorio")
        csv = self.client.get(reverse("caja:liquidacion") + "?formato=csv").content.decode()
        self.assertIn("Laboratorio;Orden", csv)

    def test_no_se_resta_si_se_desmarca_o_se_anula(self):
        o = self.orden(costo=D("100"), restar_en_liquidacion=False, estado=Estado.RECIBIDA, fecha_recibida=self.hoy)
        self.assertFalse(laboratorio_del_periodo(self.hoy, self.hoy).exists())
        o.restar_en_liquidacion = True
        o.save()
        self.assertTrue(laboratorio_del_periodo(self.hoy, self.hoy).exists())
        o.anular(self.odo, "Se repitió")
        self.assertFalse(laboratorio_del_periodo(self.hoy, self.hoy).exists())


class PdfTests(Base):
    def test_pdf_con_todo_y_anulada(self):
        o = self.orden(color="A2", material="Zirconio", dientes="16, 26, 55", adjuntos=["impresion"],
                       instrucciones="Línea\n" * 80, entrega_fecha=self.hoy, entrega_hora=time(15, 0))
        contenido = pdf.generar(o)
        self.assertTrue(contenido.startswith(b"%PDF"))
        o.anular(self.odo, "Prueba")
        self.assertTrue(pdf.generar(o).startswith(b"%PDF"))
        self.assertIn("orden-laboratorio-", pdf.nombre_archivo(o))
