from decimal import Decimal
from io import StringIO

from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse

from apps.clinica import presupuesto
from apps.clinica.models import (
    EstadoItem, EstadoPlan, Evolucion, ItemPlan, PlanTratamiento, Prestacion, RegistroOdontograma,
)
from apps.cuentas.models import Rol, Usuario
from apps.pacientes.consultas import anotar_saldo
from apps.pacientes.models import Paciente

D = Decimal


class Base(TestCase):
    def setUp(self):
        self.odo = Usuario.objects.create_user("doc", password="x-clave-larga-1", rol=Rol.ODONTOLOGO)
        self.rec = Usuario.objects.create_user("rec", password="x-clave-larga-1", rol=Rol.RECEPCION)
        self.pac = Paciente.objects.create(nombres="Ana", apellidos="Pérez", cedula="V-1")
        self.resina = Prestacion.objects.create(codigo="R1", nombre="Resina", precio=D("40"), usa_caras=True,
                                                hallazgo_odontograma="Obturación de resina")
        self.limpieza = Prestacion.objects.create(codigo="L1", nombre="Limpieza", precio=D("35"), por_diente=False)
        self.plan = PlanTratamiento.objects.create(paciente=self.pac, nombre="Plan inicial", profesional=self.odo)
        self.client.force_login(self.odo)

    def url(self, nombre, *args):
        return reverse(f"clinica:{nombre}", args=[self.pac.pk, *args])

    def item(self, prestacion=None, **kw):
        return ItemPlan.objects.create(plan=self.plan, prestacion=prestacion or self.resina, **kw)


class CatalogoTests(TestCase):
    def test_carga_la_lista_de_ejemplo_y_la_actualiza_por_codigo(self):
        call_command("cargar_prestaciones", stdout=StringIO())
        n = Prestacion.objects.count()
        self.assertGreater(n, 15)
        resina = Prestacion.objects.get(codigo="OPER-01")
        self.assertEqual(resina.hallazgo_odontograma, "Obturación de resina")
        self.assertFalse(Prestacion.objects.get(codigo="PREV-01").por_diente)
        resina.precio = D("1")
        resina.save()
        call_command("cargar_prestaciones", stdout=StringIO())
        self.assertEqual(Prestacion.objects.count(), n)
        self.assertEqual(Prestacion.objects.get(codigo="OPER-01").precio, D("30"))

    def test_si_vacio_no_toca_un_catalogo_existente(self):
        Prestacion.objects.create(codigo="X", nombre="Propia", precio=D("5"))
        call_command("cargar_prestaciones", "--si-vacio", stdout=StringIO())
        self.assertEqual(Prestacion.objects.count(), 1)


class PlanTests(Base):
    def test_crear_plan_y_agregar_items_con_descuento(self):
        r = self.client.post(self.url("planes"), {"nombre": "Plan B", "tipo": "alternativo", "profesional": self.odo.pk})
        plan = PlanTratamiento.objects.get(nombre="Plan B")
        self.assertRedirects(r, self.url("plan", plan.pk))
        self.client.post(self.url("plan", plan.pk), {"prestacion": self.resina.pk, "fase": 1, "diente": 16,
                                                     "caras_marcadas": ["O", "M"], "cantidad": 1, "descuento_pct": "10"})
        self.client.post(self.url("plan", plan.pk), {"prestacion": self.limpieza.pk, "fase": 2, "cantidad": 1,
                                                     "precio_unitario": "30", "descuento": "5"})
        a, b = plan.items.order_by("fase")
        self.assertEqual((a.diente, a.caras, a.precio_unitario, a.descuento, a.total), (16, "MO", D("40"), D("4.00"), D("36.00")))
        self.assertEqual((b.diente, b.total), (None, D("25")))
        self.assertEqual(plan.total, D("61"))
        self.assertEqual([f for f, _, _ in plan.fases()], [1, 2])

    def test_prestacion_por_diente_exige_diente_y_descuento_no_supera_precio(self):
        r = self.client.post(self.url("plan", self.plan.pk), {"prestacion": self.resina.pk, "fase": 1, "cantidad": 1})
        self.assertContains(r, "indica cuál")
        r = self.client.post(self.url("plan", self.plan.pk), {"prestacion": self.resina.pk, "fase": 1, "diente": 11,
                                                              "cantidad": 1, "descuento": "50"})
        self.assertContains(r, "no puede ser mayor")
        self.assertFalse(self.plan.items.exists())

    def test_cambiar_el_precio_de_lista_no_cambia_el_plan(self):
        i = self.item(diente=11)
        self.resina.precio = D("99")
        self.resina.save()
        i.refresh_from_db()
        self.assertEqual(i.precio_unitario, D("40"))

    def test_descuento_a_todo_el_plan_se_reparte_en_items_pendientes(self):
        a = self.item(diente=11)                                   # 40
        b = self.item(self.limpieza, cantidad=2)                   # 70
        hecho = self.item(diente=12, estado=EstadoItem.REALIZADO)  # 40, no cambia
        self.client.post(self.url("plan_descuento", self.plan.pk), {"monto": "11"})
        a.refresh_from_db(); b.refresh_from_db(); hecho.refresh_from_db()
        self.assertEqual(a.descuento + b.descuento, D("11"))
        self.assertEqual(hecho.descuento, 0)
        self.client.post(self.url("plan_descuento", self.plan.pk), {"porcentaje": "10"})
        a.refresh_from_db(); b.refresh_from_db()
        self.assertEqual((a.descuento, b.descuento), (D("4.00"), D("7.00")))

    def test_estados_y_anular_item(self):
        i = self.item(diente=11)
        self.client.post(self.url("plan_estado", self.plan.pk), {"estado": "aceptado"})
        self.plan.refresh_from_db()
        self.assertEqual(self.plan.estado, EstadoPlan.ACEPTADO)
        self.assertIsNotNone(self.plan.aceptado_en)
        r = self.client.post(self.url("plan_estado", self.plan.pk), {"estado": "borrador"})
        self.plan.refresh_from_db()
        self.assertEqual(self.plan.estado, EstadoPlan.ACEPTADO)
        self.client.post(self.url("item_anular", self.plan.pk, i.pk), {"motivo": "Cambio de plan"})
        i.refresh_from_db()
        self.assertTrue(i.anulado)
        self.assertEqual(self.plan.total, 0)

    def test_item_realizado_no_se_anula(self):
        evo = Evolucion.objects.create(paciente=self.pac, profesional=self.odo, texto="x")
        i = self.item(diente=11, estado=EstadoItem.REALIZADO, evolucion=evo)
        with self.assertRaises(ValidationError):
            i.anular(self.odo, "x")

    def test_pantallas_cargan(self):
        self.item(diente=11, descuento=D("5"))
        for url in (self.url("planes"), self.url("plan", self.plan.pk), reverse("clinica:prestaciones"),
                    reverse("pacientes:detalle", args=[self.pac.pk])):
            self.assertEqual(self.client.get(url).status_code, 200, url)


class SesionTests(Base):
    def test_evolucion_marca_items_realizados_cuenta_y_odontograma(self):
        a = self.item(diente=16, caras="O")
        b = self.item(self.limpieza)
        self.plan.cambiar_estado(EstadoPlan.ACEPTADO)
        r = self.client.post(self.url("evoluciones"), {"fecha": "2026-12-04T10:00", "texto": "Resina 16 O",
                                                       "items": [a.pk]})
        self.assertRedirects(r, self.url("evoluciones"))
        a.refresh_from_db(); self.plan.refresh_from_db()
        evo = Evolucion.objects.get()
        self.assertEqual((a.estado, a.evolucion), (EstadoItem.REALIZADO, evo))
        self.assertEqual(evo.plan, self.plan)
        self.assertEqual(self.plan.estado, EstadoPlan.EN_CURSO)
        reg = RegistroOdontograma.objects.get()
        self.assertEqual((reg.diente, reg.caras, reg.tipo, reg.hallazgo), (16, "O", "realizado", "Obturación de resina"))
        self.assertEqual(anotar_saldo(Paciente.objects.all()).get().saldo_db, D("40"))
        # La limpieza no marca el odontograma; al hacerla el plan termina.
        self.client.post(self.url("evoluciones"), {"fecha": "2026-12-05T10:00", "texto": "Limpieza", "items": [b.pk]})
        self.plan.refresh_from_db()
        self.assertEqual(self.plan.estado, EstadoPlan.TERMINADO)
        self.assertEqual(RegistroOdontograma.objects.count(), 1)

    def test_anular_la_evolucion_devuelve_items_a_pendiente(self):
        a = self.item(diente=16)
        self.item(diente=17)
        self.client.post(self.url("evoluciones"), {"fecha": "2026-12-04T10:00", "texto": "x", "items": [a.pk]})
        evo = Evolucion.objects.get()
        self.client.post(self.url("evolucion_anular", evo.pk), {"motivo": "Paciente equivocado"})
        a.refresh_from_db(); self.plan.refresh_from_db()
        self.assertEqual((a.estado, a.evolucion), (EstadoItem.PENDIENTE, None))
        self.assertTrue(RegistroOdontograma.objects.get().anulado)
        self.assertEqual(self.plan.estado, EstadoPlan.ACEPTADO)
        self.assertEqual(self.pac.saldo(), 0)

    def test_planes_no_aceptados_no_ofrecen_items(self):
        a = self.item(diente=16)
        self.plan.cambiar_estado(EstadoPlan.NO_ACEPTADO)
        r = self.client.get(self.url("evoluciones"))
        self.assertNotContains(r, 'name="items"')
        self.client.post(self.url("evoluciones"), {"fecha": "2026-12-04T10:00", "texto": "x", "items": [a.pk]})
        a.refresh_from_db()
        self.assertEqual(a.estado, EstadoItem.PENDIENTE)


class PresupuestoTests(Base):
    def setUp(self):
        super().setUp()
        self.item(diente=16, caras="O", fase=1, descuento=D("4"))
        self.item(self.limpieza, fase=2)
        self.plan.notas = "Traer radiografía"
        self.plan.save()

    def texto(self, formato):
        return presupuesto.generar(self.plan, formato, comprimir=False).decode("latin-1")

    def test_detallado_lleva_precios_y_totales(self):
        t = self.texto("detallado")
        self.assertTrue(t.startswith("%PDF"))
        for esperado in ("Resina", "Limpieza", "Fase 1", "Fase 2", "Subtotal fase", "36,00 USD", "71,00 USD",
                         "Traer radiograf"):
            self.assertIn(esperado, t)

    def test_solo_total_sin_precios_por_item(self):
        t = self.texto("total")
        self.assertIn("Resina", t)
        self.assertIn("71,00 USD", t)
        self.assertNotIn("36,00", t)
        self.assertNotIn("Subtotal fase", t)

    def test_sin_montos(self):
        t = self.texto("sin_montos")
        self.assertIn("Resina", t)
        self.assertNotIn("USD", t.split("Plan de tratamiento", 1)[1].split("Firma")[0].replace("Montos en USD", ""))
        self.assertNotIn("71,00", t)

    def test_descarga_y_permisos(self):
        for formato in presupuesto.FORMATOS:
            r = self.client.get(self.url("presupuesto", self.plan.pk, formato))
            self.assertEqual(r["Content-Type"], "application/pdf")
            self.assertTrue(r.content.startswith(b"%PDF"))
        # Recepción descarga el presupuesto, pero no entra a editar planes.
        self.client.force_login(self.rec)
        self.assertEqual(self.client.get(self.url("presupuesto", self.plan.pk, "total")).status_code, 200)
        self.assertEqual(self.client.get(self.url("planes")).status_code, 403)
        self.assertEqual(self.client.get(self.url("plan", self.plan.pk)).status_code, 403)
        r = self.client.post(self.url("plan_descuento", self.plan.pk), {"porcentaje": "50"})
        self.assertEqual(r.status_code, 403)
        r = self.client.get(reverse("pacientes:detalle", args=[self.pac.pk]))
        self.assertContains(r, "Plan inicial")
        self.assertNotContains(r, self.url("plan", self.plan.pk) + '"')


class ListaDePreciosTests(Base):
    def setUp(self):
        super().setUp()
        self.admin = Usuario.objects.create_user("aaron", password="x-clave-larga-1", rol=Rol.ODONTOLOGO,
                                                 is_superuser=True, is_staff=True)

    def test_solo_el_administrador_edita(self):
        r = self.client.get(reverse("clinica:prestaciones"))
        self.assertContains(r, "Resina")
        self.assertNotContains(r, 'name="precio_')
        for url in (reverse("clinica:prestacion_nueva"), reverse("clinica:prestacion_editar", args=[self.resina.pk])):
            self.assertEqual(self.client.get(url).status_code, 403)
        r = self.client.post(reverse("clinica:prestaciones_precios"), {f"precio_{self.resina.pk}": "1"})
        self.assertEqual(r.status_code, 403)
        self.client.force_login(self.rec)
        self.assertEqual(self.client.get(reverse("clinica:prestaciones")).status_code, 200)

    def test_cambiar_precios_no_toca_planes_hechos(self):
        item = self.item(diente=11)
        self.client.force_login(self.admin)
        self.assertContains(self.client.get(reverse("clinica:prestaciones")), f'name="precio_{self.resina.pk}"')
        r = self.client.post(reverse("clinica:prestaciones_precios"),
                             {f"precio_{self.resina.pk}": "55,50", f"precio_{self.limpieza.pk}": "abc"})
        self.assertRedirects(r, reverse("clinica:prestaciones"))
        self.resina.refresh_from_db(); self.limpieza.refresh_from_db(); item.refresh_from_db()
        self.assertEqual(self.resina.precio, D("55.50"))
        self.assertEqual(self.limpieza.precio, D("35"))
        self.assertEqual(item.precio_unitario, D("40"))
        self.assertEqual(self.item(diente=12).precio_unitario, D("55.50"))

    def test_agregar_editar_y_desactivar(self):
        self.client.force_login(self.admin)
        r = self.client.post(reverse("clinica:prestacion_nueva"), {
            "nombre": "Carilla", "categoria": "Estética", "precio": "200", "por_diente": "on",
            "hallazgo_odontograma": "Corona", "activo": "on"})
        self.assertRedirects(r, reverse("clinica:prestaciones"))
        carilla = Prestacion.objects.get(nombre="Carilla")
        self.assertIsNone(carilla.codigo)
        self.client.post(reverse("clinica:prestacion_editar", args=[carilla.pk]), {
            "nombre": "Carilla de porcelana", "categoria": "Prótesis", "precio": "220", "por_diente": "on",
            "hallazgo_odontograma": ""})
        carilla.refresh_from_db()
        self.assertEqual((carilla.nombre, carilla.categoria, carilla.activo), ("Carilla de porcelana", "Prótesis", False))
        self.assertNotContains(self.client.get(reverse("clinica:prestaciones")), "<td>Carilla de porcelana")
        self.assertContains(self.client.get(reverse("clinica:prestaciones") + "?inactivas=1"), "Carilla de porcelana")
        r = self.client.get(self.url("plan", self.plan.pk))
        self.assertNotContains(r, "Carilla de porcelana")


class CarasSoloDondeTienenSentidoTests(Base):
    def test_el_selector_de_caras_solo_aplica_a_tratamientos_con_caras(self):
        extraccion = Prestacion.objects.create(codigo="X1", nombre="Extracción", precio=D("30"))
        self.resina.usa_caras = True
        self.resina.save()
        r = self.client.get(self.url("plan", self.plan.pk))
        self.assertContains(r, 'id="campo-caras"')
        self.assertContains(r, f"[{self.resina.pk}]")
        self.client.post(self.url("plan", self.plan.pk), {"prestacion": extraccion.pk, "fase": 1, "diente": 38,
                                                          "caras_marcadas": ["O"], "cantidad": 1})
        self.client.post(self.url("plan", self.plan.pk), {"prestacion": self.resina.pk, "fase": 1, "diente": 16,
                                                          "caras_marcadas": ["O", "D"], "cantidad": 1})
        self.assertEqual(self.plan.items.get(prestacion=extraccion).caras, "")
        self.assertEqual(self.plan.items.get(prestacion=self.resina).caras, "OD")

    def test_lista_de_ejemplo_marca_caras_en_resinas_y_no_en_extracciones(self):
        call_command("cargar_prestaciones", stdout=StringIO())
        self.assertTrue(Prestacion.objects.get(codigo="OPER-02").usa_caras)
        self.assertTrue(Prestacion.objects.get(codigo="PREV-03").usa_caras)
        for codigo in ("CIRU-02", "PREV-01", "ENDO-01", "PROT-03", "IMPL-01"):
            self.assertFalse(Prestacion.objects.get(codigo=codigo).usa_caras, codigo)
