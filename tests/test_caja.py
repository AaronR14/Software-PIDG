from datetime import timedelta
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from apps.agenda.models import Cita, EstadoCita
from apps.caja import recibo
from apps.caja.models import CierreCaja, MedioPago, Pago
from apps.caja.resumen import resumen_del_dia
from apps.clinica.models import Evolucion, ItemPlan, PlanTratamiento, Prestacion
from apps.cuentas.models import Rol, Usuario
from apps.pacientes.models import Paciente

D = Decimal


class Base(TestCase):
    def setUp(self):
        self.odo = Usuario.objects.create_user("doc", password="x-clave-larga-1", rol=Rol.ODONTOLOGO,
                                               first_name="Carla", last_name="Ruiz")
        self.odo2 = Usuario.objects.create_user("doc2", password="x-clave-larga-1", rol=Rol.ODONTOLOGO,
                                                first_name="Pedro", last_name="Lara")
        self.rec = Usuario.objects.create_user("rec", password="x-clave-larga-1", rol=Rol.RECEPCION)
        self.pac = Paciente.objects.create(nombres="Ana", apellidos="Pérez", cedula="V-1")
        self.resina = Prestacion.objects.create(codigo="R1", nombre="Resina", precio=D("40"))
        self.plan = PlanTratamiento.objects.create(paciente=self.pac, nombre="Plan inicial", profesional=self.odo)
        self.client.force_login(self.rec)

    def realizar(self, precio="40", profesional=None):
        item = ItemPlan.objects.create(plan=self.plan, prestacion=self.resina, diente="16", precio_unitario=D(precio))
        evo = Evolucion.objects.create(paciente=self.pac, profesional=profesional or self.odo, texto="Resina")
        evo.marcar_items([item], profesional or self.odo)
        return item

    def cobrar(self, **datos):
        base = {"medio": "efectivo", "monto": "", "monto_bs": "", "tasa": "", "referencia": "",
                "odontologo": "", "plan": "", "notas": ""}
        base.update(datos)
        return self.client.post(reverse("caja:cobrar", args=[self.pac.pk]), base)


class CobroTests(Base):
    def test_recepcion_cobra_en_dolares_y_baja_el_saldo(self):
        self.realizar("40")
        r = self.cobrar(medio="zelle", monto="25", referencia="ZL-1", odontologo=self.odo.pk)
        pago = Pago.objects.get()
        self.assertRedirects(r, reverse("caja:pago", args=[pago.pk]))
        self.assertEqual(pago.monto, D("25"))
        self.assertIsNone(pago.monto_bs)
        self.assertEqual(pago.creado_por, self.rec)
        self.assertEqual(pago.odontologo, self.odo)
        self.assertEqual(self.pac.saldo(), D("15"))

    def test_pago_en_bolivares_calcula_los_dolares_con_la_tasa(self):
        self.cobrar(medio="pago_movil", monto_bs="3650", tasa="36.5", referencia="0102")
        pago = Pago.objects.get()
        self.assertEqual(pago.monto, D("100.00"))
        self.assertEqual(pago.monto_bs, D("3650"))

    def test_pago_en_bolivares_con_monto_en_dolares_calcula_los_bolivares(self):
        self.cobrar(medio="punto_venta", monto="20", tasa="36.5")
        pago = Pago.objects.get()
        self.assertEqual(pago.monto_bs, D("730.00"))

    def test_pago_en_bolivares_exige_tasa(self):
        r = self.cobrar(medio="transferencia", monto_bs="1000")
        self.assertEqual(r.status_code, 200)
        self.assertIn("tasa", r.context["form"].errors)
        self.assertFalse(Pago.objects.exists())

    def test_efectivo_en_dolares_ignora_bolivares(self):
        self.cobrar(medio="efectivo", monto="10", monto_bs="500", tasa="50")
        pago = Pago.objects.get()
        self.assertEqual(pago.monto, D("10"))
        self.assertIsNone(pago.monto_bs)
        self.assertIsNone(pago.tasa)

    def test_sin_monto_no_registra(self):
        r = self.cobrar(medio="zelle")
        self.assertEqual(r.status_code, 200)
        self.assertIn("monto", r.context["form"].errors)

    def test_formulario_sugiere_saldo_y_odontologo_que_atendio_hoy(self):
        self.realizar("40", profesional=self.odo2)
        r = self.client.get(reverse("caja:cobrar", args=[self.pac.pk]))
        self.assertEqual(r.context["form"].initial["monto"], D("40"))
        self.assertEqual(r.context["form"].initial["odontologo"], self.odo2.pk)

    def test_formulario_descuenta_el_saldo_a_favor_del_monto_sugerido(self):
        Pago.objects.create(paciente=self.pac, monto=D("15"), medio=MedioPago.EFECTIVO)  # queda a favor
        self.realizar("40", profesional=self.odo2)
        r = self.client.get(reverse("caja:cobrar", args=[self.pac.pk]))
        self.assertEqual(r.context["saldo_a_favor"], D("15"))
        self.assertEqual(r.context["form"].initial["monto"], D("25"))

    def test_no_acepta_tratamiento_de_otro_paciente(self):
        otro = Paciente.objects.create(nombres="Luis", apellidos="Gómez")
        plan_otro = PlanTratamiento.objects.create(paciente=otro, nombre="X", profesional=self.odo)
        item = ItemPlan.objects.create(plan=plan_otro, prestacion=self.resina, diente="16")
        r = self.cobrar(monto="10", **{f"item_{item.pk}": "on"})
        self.assertEqual(r.status_code, 200)
        self.assertFalse(Pago.objects.exists())

    def test_anular_pago_con_motivo_devuelve_la_deuda(self):
        self.realizar("40")
        pago = Pago.objects.create(paciente=self.pac, monto=D("40"))
        self.assertEqual(self.pac.saldo(), D("0"))
        self.client.post(reverse("caja:anular", args=[pago.pk]), {"motivo": "Monto equivocado"})
        pago.refresh_from_db()
        self.assertTrue(pago.anulado)
        self.assertEqual(pago.anulado_por, self.rec)
        self.assertEqual(self.pac.saldo(), D("40"))

    def test_anular_no_redirige_fuera(self):
        pago = Pago.objects.create(paciente=self.pac, monto=D("5"))
        r = self.client.post(reverse("caja:anular", args=[pago.pk]), {"motivo": "x", "volver": "https://malo.com/"})
        self.assertEqual(r.url, reverse("caja:cuenta", args=[self.pac.pk]))

    def test_recibo_pdf(self):
        pago = Pago.objects.create(paciente=self.pac, monto=D("40"), medio=MedioPago.PAGO_MOVIL,
                                   monto_bs=D("1460"), tasa=D("36.5"), creado_por=self.rec)
        r = self.client.get(reverse("caja:recibo", args=[pago.pk]))
        self.assertEqual(r["Content-Type"], "application/pdf")
        self.assertTrue(r.content.startswith(b"%PDF"))
        texto = recibo.generar(pago, comprimir=False)
        self.assertIn(b"Recibo N", texto)
        self.assertIn(b"1.460,00", texto)

    def test_estado_de_cuenta_con_saldo_corrido(self):
        self.realizar("40")
        Pago.objects.create(paciente=self.pac, monto=D("15"))
        r = self.client.get(reverse("caja:cuenta", args=[self.pac.pk]))
        self.assertEqual(r.status_code, 200)
        movs = r.context["movimientos"]
        self.assertEqual(movs[0]["saldo"], D("25"))
        self.assertEqual(movs[-1]["saldo"], D("40"))


class CajaDelDiaTests(Base):
    def test_totales_por_medio_y_por_odontologo(self):
        self.realizar("40", profesional=self.odo)
        Pago.objects.create(paciente=self.pac, monto=D("40"), medio=MedioPago.EFECTIVO, odontologo=self.odo)
        Pago.objects.create(paciente=self.pac, monto=D("10"), medio=MedioPago.PAGO_MOVIL, monto_bs=D("365"),
                            tasa=D("36.5"), odontologo=self.odo2)
        Pago.objects.create(paciente=self.pac, monto=D("5"), medio=MedioPago.ZELLE)
        anulado = Pago.objects.create(paciente=self.pac, monto=D("99"), medio=MedioPago.EFECTIVO)
        anulado.anular(self.rec, "error")
        # Pago de ayer: no cuenta hoy.
        Pago.objects.create(paciente=self.pac, monto=D("7"), fecha=timezone.now() - timedelta(days=1))

        res = resumen_del_dia(timezone.localdate())
        self.assertEqual(res["total"], D("55"))
        self.assertEqual(res["total_bs"], D("365"))
        medios = {m["etiqueta"]: m["usd"] for m in res["por_medio"]}
        self.assertEqual(medios["Efectivo en dólares"], D("40"))
        self.assertEqual(medios["Pago móvil"], D("10"))
        odos = {o["nombre"]: o for o in res["por_odontologo"]}
        self.assertEqual(odos["Carla Ruiz"]["cobrado"], D("40"))
        self.assertEqual(odos["Carla Ruiz"]["producido"], D("40"))
        self.assertEqual(odos["Pedro Lara"]["cobrado"], D("10"))
        self.assertEqual(odos["Sin asignar"]["cobrado"], D("5"))

        r = self.client.get(reverse("caja:dia"))
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "Carla Ruiz")
        self.assertIn(self.pac, list(r.context["con_deuda"]) + list(r.context["del_dia"]))

    def test_varios_pagos_del_mismo_medio_y_odontologo_se_suman(self):
        # Con horas distintas: antes el orden por fecha partía la suma y solo quedaba el último pago.
        ahora = timezone.now()
        for i, monto in enumerate(["20", "30", "50"]):
            Pago.objects.create(paciente=self.pac, monto=D(monto), medio=MedioPago.EFECTIVO, odontologo=self.odo,
                                fecha=ahora - timedelta(minutes=10 * i))
        res = resumen_del_dia(timezone.localdate())
        self.assertEqual(res["total"], D("100"))
        self.assertEqual(res["n"], 3)
        self.assertEqual(res["efectivo_usd_esperado"], D("100"))
        odos = {o["nombre"]: o for o in res["por_odontologo"]}
        self.assertEqual(odos["Carla Ruiz"]["cobrado"], D("100"))
        self.assertEqual(odos["Carla Ruiz"]["n"], 3)

    def test_ver_otro_dia(self):
        Pago.objects.create(paciente=self.pac, monto=D("7"), fecha=timezone.now() - timedelta(days=1))
        ayer = timezone.localdate() - timedelta(days=1)
        r = self.client.get(reverse("caja:dia"), {"fecha": ayer.isoformat()})
        self.assertEqual(r.context["resumen"]["total"], D("7"))

    def test_cierre_bloquea_pagos_y_anulaciones_hasta_reabrir(self):
        pago = Pago.objects.create(paciente=self.pac, monto=D("40"), medio=MedioPago.EFECTIVO)
        r = self.client.post(reverse("caja:cerrar"), {"fecha": timezone.localdate().isoformat(),
                                                      "efectivo_usd_contado": "35", "efectivo_bs_contado": "0"})
        cierre = CierreCaja.objects.get()
        self.assertEqual(cierre.creado_por, self.rec)
        self.assertEqual(cierre.diferencia_usd, D("-5"))
        self.assertEqual(cierre.resumen["total"], "40")

        r = self.cobrar(monto="10")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(Pago.objects.count(), 1)
        with self.assertRaises(ValidationError):
            pago.anular(self.rec, "x")
        # No se cierra dos veces.
        self.client.post(reverse("caja:cerrar"), {"fecha": timezone.localdate().isoformat(),
                                                  "efectivo_usd_contado": "40", "efectivo_bs_contado": "0"})
        self.assertEqual(CierreCaja.objects.count(), 1)

        self.client.post(reverse("caja:reabrir", args=[cierre.pk]), {"motivo": "Llegó un paciente tarde"})
        cierre.refresh_from_db()
        self.assertTrue(cierre.anulado)
        self.cobrar(monto="10")
        self.assertEqual(Pago.objects.count(), 2)

    def test_reabrir_exige_motivo(self):
        cierre = CierreCaja.objects.create(fecha=timezone.localdate(), efectivo_usd_contado=0, efectivo_bs_contado=0)
        self.client.post(reverse("caja:reabrir", args=[cierre.pk]), {"motivo": ""})
        cierre.refresh_from_db()
        self.assertFalse(cierre.anulado)

    def test_no_se_cierra_un_dia_futuro(self):
        manana = timezone.localdate() + timedelta(days=1)
        self.client.post(reverse("caja:cerrar"), {"fecha": manana.isoformat(), "efectivo_usd_contado": "0",
                                                  "efectivo_bs_contado": "0"})
        self.assertFalse(CierreCaja.objects.exists())

    def test_pacientes_del_dia_incluye_citas_no_canceladas(self):
        ahora = timezone.now()
        Cita.objects.create(paciente=self.pac, inicio=ahora, fin=ahora + timedelta(minutes=30),
                            estado=EstadoCita.ATENDIDA, profesional=self.odo)
        r = self.client.get(reverse("caja:dia"))
        self.assertIn(self.pac, r.context["del_dia"])

    def test_requiere_sesion(self):
        self.client.logout()
        r = self.client.get(reverse("caja:dia"))
        self.assertEqual(r.status_code, 302)


class LiquidacionTests(Base):
    def setUp(self):
        super().setUp()
        self.odo.porcentaje_clinica = D("40")
        self.odo.save()
        self.odo2.porcentaje_clinica = D("30")
        self.odo2.save()
        self.admin = Usuario.objects.create_superuser("aaron", password="x-clave-larga-1", rol=Rol.ODONTOLOGO)

    def test_porcentaje_se_guarda_en_el_pago_y_no_cambia_despues(self):
        p1 = Pago.objects.create(paciente=self.pac, monto=D("100"), odontologo=self.odo)
        self.odo.porcentaje_clinica = D("50")
        self.odo.save()
        p2 = Pago.objects.create(paciente=self.pac, monto=D("100"), odontologo=self.odo)
        self.assertEqual(p1.porcentaje_clinica, D("40"))
        self.assertEqual(p1.parte_clinica, D("40.00"))
        self.assertEqual(p2.parte_odontologo, D("50.00"))
        r = self.client.get(reverse("caja:liquidacion"))
        fila = r.context["filas"][0]
        self.assertEqual(fila["cobrado"], D("200"))
        self.assertEqual(fila["clinica"], D("90.00"))
        self.assertEqual(fila["odontologo_parte"], D("110.00"))

    def test_reporte_por_odontologo_excluye_anulados_y_separa_sin_asignar(self):
        Pago.objects.create(paciente=self.pac, monto=D("100"), odontologo=self.odo)
        Pago.objects.create(paciente=self.pac, monto=D("33.33"), odontologo=self.odo2)
        Pago.objects.create(paciente=self.pac, monto=D("10"))
        anulado = Pago.objects.create(paciente=self.pac, monto=D("500"), odontologo=self.odo)
        anulado.anular(self.rec, "error")
        r = self.client.get(reverse("caja:liquidacion"))
        filas = {f["odontologo"]: f for f in r.context["filas"]}
        self.assertEqual(filas[self.odo]["clinica"], D("40.00"))
        self.assertEqual(filas[self.odo2]["clinica"], D("10.00"))
        self.assertEqual(filas[self.odo2]["odontologo_parte"], D("23.33"))
        self.assertEqual(r.context["sin_asignar"]["cobrado"], D("10"))
        self.assertEqual(r.context["total"]["cobrado"], D("133.33"))

    def test_periodo(self):
        Pago.objects.create(paciente=self.pac, monto=D("100"), odontologo=self.odo,
                            fecha=timezone.now() - timedelta(days=40))
        Pago.objects.create(paciente=self.pac, monto=D("20"), odontologo=self.odo)
        hoy = timezone.localdate()
        r = self.client.get(reverse("caja:liquidacion"), {"desde": hoy.isoformat(), "hasta": hoy.isoformat()})
        self.assertEqual(r.context["total"]["cobrado"], D("20"))

    def test_odontologo_solo_ve_lo_suyo(self):
        Pago.objects.create(paciente=self.pac, monto=D("100"), odontologo=self.odo)
        Pago.objects.create(paciente=self.pac, monto=D("50"), odontologo=self.odo2)
        self.client.force_login(self.odo2)
        r = self.client.get(reverse("caja:liquidacion"), {"odontologo": self.odo.pk})
        self.assertEqual([f["odontologo"] for f in r.context["filas"]], [self.odo2])
        self.assertEqual(r.context["detalle"], [])

    def test_csv(self):
        Pago.objects.create(paciente=self.pac, monto=D("100"), odontologo=self.odo)
        r = self.client.get(reverse("caja:liquidacion"), {"formato": "csv"})
        texto = r.content.decode("utf-8")
        self.assertIn("100,00;;40,00;40,00;60,00", texto)

    def test_solo_administrador_edita_porcentajes(self):
        r = self.client.post(reverse("caja:porcentajes"), {f"pct_{self.odo.pk}": "10", f"pct_{self.odo2.pk}": "10"})
        self.assertEqual(r.status_code, 403)
        self.client.force_login(self.odo)
        self.assertEqual(self.client.get(reverse("caja:porcentajes")).status_code, 403)
        self.client.force_login(self.admin)
        datos = {f"pct_{u.pk}": "35,5" for u in Usuario.objects.filter(rol=Rol.ODONTOLOGO)}
        self.client.post(reverse("caja:porcentajes"), datos)
        self.odo.refresh_from_db()
        self.assertEqual(self.odo.porcentaje_clinica, D("35.5"))
        datos[f"pct_{self.odo.pk}"] = "120"
        self.client.post(reverse("caja:porcentajes"), datos)
        self.odo.refresh_from_db()
        self.assertEqual(self.odo.porcentaje_clinica, D("35.5"))
