"""Inventario (existencias, mínimo, aviso) y gastos del consultorio (USD/Bs, caja del día, resultado)."""

from datetime import timedelta
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from apps.caja.models import CierreCaja, MedioPago, Pago, TasaCambio
from apps.caja.resumen import resumen_del_dia
from apps.cuentas.models import Rol, Usuario
from apps.gastos.models import CategoriaGasto, Gasto
from apps.inventario.models import Material, Movimiento, TipoMovimiento
from apps.pacientes.models import Paciente

D = Decimal
CLAVE = "x-clave-larga-1"


class Base(TestCase):
    def setUp(self):
        self.admin = Usuario.objects.create_superuser("aaron", password=CLAVE, first_name="Aaron")
        self.odo = Usuario.objects.create_user("doc", password=CLAVE, rol=Rol.ODONTOLOGO, first_name="Carla",
                                               porcentaje_clinica=D("40"))
        self.rec = Usuario.objects.create_user("rec", password=CLAVE, rol=Rol.RECEPCION, first_name="Luisa")
        self.hoy = timezone.localdate()


class InventarioTests(Base):
    def setUp(self):
        super().setUp()
        self.guantes = Material.objects.create(nombre="Guantes M", unidad="caja", minimo=D("2"), proveedor="Dental Caracas")
        Movimiento.objects.create(material=self.guantes, tipo=TipoMovimiento.ENTRADA, cantidad=D("5"), costo=D("8"))

    def test_existencia_sigue_a_los_movimientos_y_anular(self):
        self.guantes.refresh_from_db()
        self.assertEqual((self.guantes.existencia, self.guantes.costo), (D("5"), D("8")))
        salida = Movimiento.objects.create(material=self.guantes, tipo=TipoMovimiento.SALIDA, cantidad=D("-4"))
        self.guantes.refresh_from_db()
        self.assertEqual(self.guantes.existencia, D("1"))
        self.assertTrue(self.guantes.bajo_minimo)
        self.assertEqual(self.guantes.faltan, D("1"))
        self.assertIn(self.guantes, Material.objects.bajo_minimo())
        salida.anular(self.admin, "Error")
        self.guantes.refresh_from_db()
        self.assertEqual(self.guantes.existencia, D("5"))
        self.assertNotIn(self.guantes, Material.objects.bajo_minimo())

    def test_no_sale_mas_de_lo_que_hay(self):
        with self.assertRaises(ValidationError):
            Movimiento.objects.create(material=self.guantes, tipo=TipoMovimiento.SALIDA, cantidad=D("-6"))

    def test_asistente_registra_salida_rapida_y_el_menu_avisa(self):
        self.client.force_login(self.rec)
        r = self.client.post(reverse("inventario:salida_rapida", args=[self.guantes.pk]), {"cantidad": "3"})
        self.assertEqual(r.status_code, 302)
        self.guantes.refresh_from_db()
        self.assertEqual(self.guantes.existencia, D("2"))
        pagina = self.client.get(reverse("inventario:lista")).content.decode()
        self.assertIn('title="Materiales que llegaron al mínimo o están por vencer">1</span>', pagina)
        self.assertIn("Comprar", pagina)
        compras = self.client.get(reverse("inventario:comprar")).content.decode()
        self.assertIn("Dental Caracas", compras)
        self.assertIn("Guantes M", compras)

    def test_odontologo_crea_material_con_existencia_inicial(self):
        self.client.force_login(self.odo)
        r = self.client.post(reverse("inventario:nuevo"), {
            "nombre": "Anestesia lidocaína", "categoria": "Anestesia", "unidad": "carpule",
            "existencia_inicial": "50", "minimo": "20", "proveedor": "", "costo": "", "vence": "", "notas": ""})
        self.assertRedirects(r, reverse("inventario:lista"))
        m = Material.objects.get(nombre="Anestesia lidocaína")
        self.assertEqual(m.existencia, D("50"))
        self.assertEqual(m.movimientos.get().tipo, TipoMovimiento.AJUSTE)

    def test_ajuste_por_conteo_anota_la_diferencia(self):
        self.client.force_login(self.rec)
        url = reverse("inventario:movimiento", args=[self.guantes.pk, "ajuste"])
        self.client.post(url, {"conteo": "3", "nota": "Conteo de fin de mes"})
        self.guantes.refresh_from_db()
        self.assertEqual(self.guantes.existencia, D("3"))
        self.assertEqual(self.guantes.movimientos.vigentes().filter(tipo="ajuste").get().cantidad, D("-2"))

    def test_entrada_con_vencimiento_y_aviso(self):
        vence = self.hoy + timedelta(days=10)
        Movimiento.objects.create(material=self.guantes, tipo=TipoMovimiento.ENTRADA, cantidad=D("1"), vence=vence)
        self.guantes.refresh_from_db()
        self.assertEqual(self.guantes.vence, vence)
        self.assertIn(self.guantes, Material.objects.por_vencer())

    def test_entrada_anotada_en_gastos(self):
        self.client.force_login(self.admin)
        r = self.client.post(reverse("inventario:movimiento", args=[self.guantes.pk, "entrada"]), {
            "cantidad": "10", "fecha": self.hoy.isoformat(), "costo": "7.50", "vence": "", "nota": "",
            "anotar_gasto": "on"})
        mov = Movimiento.objects.filter(tipo="entrada").latest("creado_en")
        self.assertRedirects(r, f"{reverse('gastos:nuevo')}?movimiento={mov.pk}")
        pagina = self.client.get(r.url).content.decode()
        self.assertIn('value="75.00"', pagina)  # 10 × 7,50 viene escrito
        cat = CategoriaGasto.objects.get(nombre="Materiales e insumos")
        self.client.post(reverse("gastos:nuevo"), {
            "movimiento": mov.pk, "fecha": self.hoy.isoformat(), "categoria": cat.pk, "descripcion": "Guantes",
            "medio": MedioPago.ZELLE, "monto": "75", "referencia": "", "notas": "", "proveedor": ""})
        gasto = Gasto.objects.get()
        self.assertEqual((gasto.movimiento, gasto.monto), (mov, D("75")))

    def test_odontologo_no_ve_casilla_de_gasto(self):
        self.client.force_login(self.odo)
        pagina = self.client.get(reverse("inventario:movimiento", args=[self.guantes.pk, "entrada"])).content.decode()
        self.assertNotIn("anotar_gasto", pagina)


class GastosTests(Base):
    def setUp(self):
        super().setUp()
        self.cat = CategoriaGasto.objects.get(nombre="Otros")
        TasaCambio.objects.create(fecha=self.hoy, euro=D("100"))

    def datos(self, **extra):
        base = {"fecha": self.hoy.isoformat(), "categoria": self.cat.pk, "descripcion": "Botellones de agua",
                "proveedor": "", "medio": MedioPago.EFECTIVO, "monto": "10", "referencia": "", "notas": ""}
        base.update(extra)
        return base

    def test_categorias_iniciales(self):
        self.assertTrue(CategoriaGasto.objects.filter(nombre="Alquiler y condominio").exists())

    def test_solo_admin_ve_la_lista(self):
        for u in (self.odo, self.rec):
            self.client.force_login(u)
            self.assertEqual(self.client.get(reverse("gastos:lista")).status_code, 403)
        self.client.force_login(self.odo)
        self.assertEqual(self.client.get(reverse("gastos:nuevo")).status_code, 403)
        self.client.force_login(self.admin)
        self.assertEqual(self.client.get(reverse("gastos:lista")).status_code, 200)

    def test_gasto_en_bolivares_se_convierte_con_la_tasa(self):
        self.client.force_login(self.admin)
        r = self.client.post(reverse("gastos:nuevo"), self.datos(medio=MedioPago.PAGO_MOVIL, monto="",
                                                                 monto_bs="2500", tasa="100"))
        self.assertRedirects(r, reverse("gastos:lista"))
        g = Gasto.objects.get()
        self.assertEqual((g.monto, g.monto_bs, g.tasa), (D("25.00"), D("2500"), D("100")))

    def test_salida_de_caja_resta_del_efectivo_esperado(self):
        p = Paciente.objects.create(nombres="Ana", apellidos="Pérez", cedula="V-1")
        Pago.objects.create(paciente=p, monto=D("50"), medio=MedioPago.EFECTIVO, odontologo=self.odo)
        self.client.force_login(self.rec)
        r = self.client.post(reverse("gastos:nuevo"), self.datos(de_caja="on"))
        self.assertRedirects(r, f"{reverse('caja:dia')}?fecha={self.hoy.isoformat()}")
        Gasto.objects.create(fecha=self.hoy, categoria=self.cat, descripcion="Mensajero", medio=MedioPago.EFECTIVO_BS,
                             monto=D("2"), monto_bs=D("200"), tasa=D("100"), de_caja=True)
        resumen = resumen_del_dia(self.hoy)
        self.assertEqual(resumen["efectivo_usd_esperado"], D("40"))
        self.assertEqual(resumen["efectivo_bs_esperado"], D("-200"))
        pagina = self.client.get(reverse("caja:dia")).content.decode()
        self.assertIn("Botellones de agua", pagina)
        self.assertIn("Salidas de efectivo", pagina)

    def test_no_sale_de_caja_si_no_es_efectivo_ni_con_caja_cerrada(self):
        self.client.force_login(self.admin)
        r = self.client.post(reverse("gastos:nuevo"), self.datos(medio=MedioPago.ZELLE, de_caja="on"))
        self.assertEqual(r.status_code, 200)
        self.assertFalse(Gasto.objects.exists())
        CierreCaja.objects.create(fecha=self.hoy, efectivo_usd_contado=0, efectivo_bs_contado=0)
        r = self.client.post(reverse("gastos:nuevo"), self.datos(de_caja="on"))
        self.assertContains(r, "ya está cerrada")
        self.assertFalse(Gasto.objects.exists())
        # Un gasto que no salió de la gaveta sí se anota con la caja cerrada.
        self.client.post(reverse("gastos:nuevo"), self.datos())
        self.assertEqual(Gasto.objects.count(), 1)

    def test_resultado_del_periodo(self):
        p = Paciente.objects.create(nombres="Ana", apellidos="Pérez", cedula="V-1")
        Pago.objects.create(paciente=p, monto=D("100"), medio=MedioPago.ZELLE, odontologo=self.odo)
        Gasto.objects.create(fecha=self.hoy, categoria=self.cat, descripcion="Luz", medio=MedioPago.ZELLE,
                             monto=D("15"))
        anulado = Gasto.objects.create(fecha=self.hoy, categoria=self.cat, descripcion="Error",
                                       medio=MedioPago.ZELLE, monto=D("99"))
        anulado.anular(self.admin, "repetido")
        self.client.force_login(self.admin)
        r = self.client.get(reverse("gastos:lista"))
        res = r.context["resultado"]
        self.assertEqual((res["cobrado"], res["odontologos"], res["clinica"], res["gastos"], res["queda"]),
                         (D("100"), D("60"), D("40"), D("15"), D("25")))
        csv = self.client.get(reverse("gastos:lista") + "?formato=csv").content.decode()
        self.assertIn("Luz", csv)
        self.assertNotIn("Error", csv)

    def test_menu_muestra_inventario_y_gastos(self):
        self.client.force_login(self.admin)
        pagina = self.client.get(reverse("gastos:lista")).content.decode()
        self.assertIn(reverse("inventario:lista"), pagina)
        self.assertNotIn("pronto</small>", pagina)
        self.client.force_login(self.odo)
        pagina = self.client.get(reverse("inventario:lista")).content.decode()
        self.assertIn(reverse("inventario:lista"), pagina)
        self.assertNotIn(reverse("gastos:lista"), pagina)
