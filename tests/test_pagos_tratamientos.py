from datetime import date
from decimal import Decimal

from django.urls import reverse

from apps.caja import aplicaciones, liquidacion, recibo
from apps.caja.models import AplicacionPago, Pago
from apps.clinica.models import ItemPlan, MaterialCasaDental

from .test_caja import Base

D = Decimal


class PagoPorTratamientoTests(Base):
    def item(self, precio="40", realizado=False):
        if realizado:
            return self.realizar(precio)
        return ItemPlan.objects.create(plan=self.plan, prestacion=self.resina, diente="16", precio_unitario=D(precio))

    def estado(self, item):
        return aplicaciones.anotar([ItemPlan.objects.get(pk=item.pk)])[0]

    def test_pagar_un_tratamiento_completo_lo_marca_pagado(self):
        a = self.item("40", realizado=True)
        b = self.item("30")
        r = self.cobrar(monto="40", odontologo=self.odo.pk, **{f"item_{a.pk}": "on", f"aplicar_{a.pk}": "40"})
        pago = Pago.objects.get()
        self.assertRedirects(r, reverse("caja:pago", args=[pago.pk]))
        self.assertEqual(self.estado(a).estado_pago, "pagado")
        self.assertEqual(self.estado(b).estado_pago, "sin_pagar")
        self.assertEqual(pago.plan, self.plan)

    def test_pago_menor_queda_como_abono_no_pagado(self):
        a = self.item("40", realizado=True)
        self.cobrar(monto="25", **{f"item_{a.pk}": "on", f"aplicar_{a.pk}": "25"})
        i = self.estado(a)
        self.assertEqual(i.estado_pago, "abonado")
        self.assertEqual(i.por_pagar, D("15"))
        # Completa después con otro pago.
        self.cobrar(monto="15", **{f"item_{a.pk}": "on"})
        self.assertEqual(self.estado(a).estado_pago, "pagado")

    def test_si_el_monto_no_alcanza_pide_bajar_el_abono(self):
        a = self.item("40", realizado=True)
        r = self.cobrar(monto="25", **{f"item_{a.pk}": "on", f"aplicar_{a.pk}": "40"})
        self.assertEqual(r.status_code, 200)
        self.assertFalse(Pago.objects.exists())
        self.assertTrue(r.context["errores"])

    def test_no_se_aplica_mas_de_lo_que_falta(self):
        a = self.item("40", realizado=True)
        r = self.cobrar(monto="60", **{f"item_{a.pk}": "on", f"aplicar_{a.pk}": "60"})
        self.assertEqual(r.status_code, 200)
        self.assertFalse(Pago.objects.exists())

    def test_lo_que_sobra_queda_a_favor_y_se_usa_despues(self):
        a = self.item("40", realizado=True)
        b = self.item("30")
        self.cobrar(monto="50", **{f"item_{a.pk}": "on"})
        self.assertEqual(aplicaciones.saldo_a_favor(self.pac), D("10"))
        # Siguiente cobro: usa los 10 a favor y el paciente entrega 20.
        r = self.cobrar(monto="20", usar_saldo="1", **{f"item_{b.pk}": "on"})
        nuevo = Pago.objects.order_by("-id").first()
        self.assertRedirects(r, reverse("caja:pago", args=[nuevo.pk]))
        self.assertEqual(self.estado(b).estado_pago, "pagado")
        self.assertEqual(aplicaciones.saldo_a_favor(self.pac), D("0"))
        filas = aplicaciones.aplicaciones_de_recibo(nuevo)
        self.assertEqual(filas[0]["saldo"], D("10"))
        self.assertEqual(filas[0]["propio"], D("20"))

    def test_pagar_solo_con_saldo_a_favor_no_crea_pago(self):
        b = self.item("30")
        self.cobrar(monto="30")  # abono sin tratamiento
        self.assertEqual(aplicaciones.saldo_a_favor(self.pac), D("30"))
        r = self.cobrar(usar_saldo="1", **{f"item_{b.pk}": "on"})
        self.assertRedirects(r, reverse("caja:cuenta", args=[self.pac.pk]))
        self.assertEqual(Pago.objects.count(), 1)
        self.assertEqual(self.estado(b).estado_pago, "pagado")

    def test_varios_tratamientos_en_un_pago(self):
        a = self.item("40", realizado=True)
        b = self.item("30", realizado=True)
        self.cobrar(monto="70", **{f"item_{a.pk}": "on", f"item_{b.pk}": "on"})
        self.assertEqual(AplicacionPago.objects.count(), 2)
        self.assertEqual({self.estado(a).estado_pago, self.estado(b).estado_pago}, {"pagado"})

    def test_anular_pago_devuelve_el_tratamiento_a_sin_pagar(self):
        a = self.item("40", realizado=True)
        self.cobrar(monto="40", **{f"item_{a.pk}": "on"})
        Pago.objects.get().anular(self.rec, "error")
        self.assertEqual(self.estado(a).estado_pago, "sin_pagar")

    def test_material_de_casa_dental_se_cubre_primero(self):
        a = self.item("40", realizado=True)
        MaterialCasaDental.objects.create(item=a, descripcion="Sellante", casa_dental="Magic", monto=D("12"),
                                          odontologo=self.odo)
        self.cobrar(monto="20", **{f"item_{a.pk}": "on", f"aplicar_{a.pk}": "20"})
        i = self.estado(a)
        self.assertEqual(i.total, D("52"))
        self.assertEqual(i.estado_pago, "abonado")
        self.assertTrue(i.materiales_pagados)

    def test_formulario_marca_lo_realizado_hoy(self):
        a = self.item("40", realizado=True)
        b = self.item("30")
        r = self.client.get(reverse("caja:cobrar", args=[self.pac.pk]))
        marcados = {i.pk for i in r.context["cobrables"] if i.marcado}
        self.assertEqual(marcados, {a.pk})
        self.assertIn(b.pk, {i.pk for i in r.context["cobrables"]})

    def test_liquidacion_no_cambia_por_repartir_el_pago(self):
        self.odo.porcentaje_clinica = D("40")
        self.odo.save()
        a = self.item("40", realizado=True)
        b = self.item("60", realizado=True)
        self.cobrar(monto="120", odontologo=self.odo.pk, **{f"item_{a.pk}": "on", f"item_{b.pk}": "on"})
        hoy = date.today()
        filas, _, total = liquidacion.liquidar(liquidacion.pagos_del_periodo(hoy, hoy))
        self.assertEqual(total["cobrado"], D("120"))
        self.assertEqual(total["clinica"], D("48"))

    def test_recibo_lista_los_tratamientos(self):
        a = self.item("40", realizado=True)
        self.cobrar(monto="50", **{f"item_{a.pk}": "on"})
        pdf = recibo.generar(Pago.objects.get(), comprimir=False)
        self.assertIn(b"Tratamientos que paga este recibo", pdf)
        self.assertIn(b"Queda a favor", pdf)
        r = self.client.get(reverse("caja:pago", args=[Pago.objects.get().pk]))
        self.assertContains(r, "Tratamientos que paga")
        self.assertContains(r, "Pagado")


class MigracionPagosAntiguosTests(Base):
    def test_pagos_viejos_se_asignan_a_lo_realizado_en_orden(self):
        import importlib

        from django.apps import apps as django_apps

        mig = importlib.import_module("apps.caja.migrations.0005_pagos_por_tratamiento")
        a = self.realizar("40")
        b = self.realizar("30")
        Pago.objects.create(paciente=self.pac, monto=D("50"))
        Pago.objects.create(paciente=self.pac, monto=D("30"))
        mig.asignar_pagos_antiguos(django_apps, None)
        ea, eb = aplicaciones.anotar(ItemPlan.objects.filter(pk__in=[a.pk, b.pk]).order_by("id"))
        self.assertEqual(ea.estado_pago, "pagado")
        self.assertEqual(eb.estado_pago, "pagado")
        self.assertEqual(aplicaciones.saldo_a_favor(self.pac), D("10"))


class MontoInicialTests(Base):
    def test_sin_tratamientos_marcados_el_monto_viene_vacio(self):
        self.realizar("30")
        ItemPlan.objects.update(evolucion=None)  # hecho otro día: no viene marcado
        r = self.client.get(reverse("caja:cobrar", args=[self.pac.pk]))
        self.assertFalse(any(i.marcado for i in r.context["cobrables"]))
        self.assertFalse(r.context["form"].initial.get("monto"))
