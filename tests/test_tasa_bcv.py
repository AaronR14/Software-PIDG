from datetime import date, timedelta
from decimal import Decimal
from io import StringIO
from unittest import mock

from django.core.cache import cache
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from apps.caja import tasa_bcv
from apps.caja.models import OrigenTasa, Pago, TasaCambio
from apps.cuentas.models import Rol, Usuario
from apps.pacientes.models import Paciente

D = Decimal

# Recorte de la página de inicio de bcv.org.ve (estructura vista el 07/12/2026).
PAGINA = """
<div id="euro" class="col-sm-12 col-xs-12 "> <div class="field-content"> <div class="row recuadrotsmc">
 <div class="col-sm-6 col-xs-6"> <img src="/sites/default/files/euro-04_2.png"> <span> EUR </span> </div>
 <div class="col-sm-6 col-xs-6 centrado textp"><strong class="strong-tb"> 1.013,25437333</strong> </div> </div> </div> </div>
<div id="dolar" class="col-sm-12 col-xs-12 "> <div class="field-content"> <div class="row recuadrotsmc">
 <div class="col-sm-6 col-xs-6"> <span> USD</span> </div>
 <div class="col-sm-6 col-xs-6 centrado textp"> <strong class="strong-tb">936,35180000</strong> </div> </div> </div> </div>
<div class="pull-right dinpro center">Fecha Valor: <span property="dc:date" datatype="xsd:dateTime"
 content="2026-12-07T00:00:00-04:00" class="date-display-single">Lunes, 07 Diciembre 2026</span></div>
"""


class LeerPaginaTests(TestCase):
    def test_lee_euro_dolar_y_fecha_valor(self):
        t = tasa_bcv.leer_pagina(PAGINA)
        self.assertEqual(t.fecha, date(2026, 12, 7))
        self.assertEqual(t.euro, D("1013.25437333"))
        self.assertEqual(t.dolar, D("936.35180000"))

    def test_pagina_cambiada_da_error_claro(self):
        with self.assertRaises(tasa_bcv.ErrorTasa):
            tasa_bcv.leer_pagina("<html>mantenimiento</html>")


class GuardarTests(TestCase):
    def setUp(self):
        cache.clear()

    def leida(self, fecha, euro):
        return tasa_bcv.TasaLeida(fecha=fecha, euro=D(euro), dolar=None)

    def test_guarda_y_actualiza_la_misma_fecha(self):
        tasa_bcv.guardar(self.leida(date(2026, 12, 7), "1013.25"))
        tasa_bcv.guardar(self.leida(date(2026, 12, 7), "1014"))
        self.assertEqual(TasaCambio.objects.get().euro, D("1014"))

    def test_la_escrita_a_mano_no_se_pisa(self):
        TasaCambio.objects.create(fecha=date(2026, 12, 7), euro=D("1000"), origen=OrigenTasa.MANUAL)
        tasa_bcv.guardar(self.leida(date(2026, 12, 7), "1013.25"))
        self.assertEqual(TasaCambio.objects.get().euro, D("1000"))

    def test_un_salto_raro_no_se_guarda_solo(self):
        TasaCambio.objects.create(fecha=date(2026, 12, 4), euro=D("1000"))
        with self.assertRaises(tasa_bcv.ErrorTasa):
            tasa_bcv.guardar(self.leida(date(2026, 12, 7), "10.13"))
        self.assertEqual(TasaCambio.objects.count(), 1)

    def test_vigente_es_la_de_fecha_valor_que_no_pasa_de_hoy(self):
        TasaCambio.objects.create(fecha=date(2026, 12, 4), euro=D("1000"))
        TasaCambio.objects.create(fecha=date(2026, 12, 7), euro=D("1013"))
        self.assertEqual(tasa_bcv.vigente(date(2026, 12, 5)).euro, D("1000"))  # sábado: la del viernes
        self.assertEqual(tasa_bcv.vigente(date(2026, 12, 7)).euro, D("1013"))
        self.assertFalse(tasa_bcv.falta_la_de_hoy(date(2026, 12, 6)))
        self.assertTrue(tasa_bcv.falta_la_de_hoy(date(2026, 12, 8)))
        self.assertTrue(tasa_bcv.es_vieja(tasa_bcv.vigente(date(2026, 12, 14)), date(2026, 12, 14)))

    def test_descarga_fallida_deja_el_error_para_mostrarlo(self):
        with mock.patch.object(tasa_bcv, "_bajar", side_effect=OSError("caído")):
            with self.assertRaises(tasa_bcv.ErrorTasa):
                tasa_bcv.actualizar()
        self.assertIn("bcv.org.ve", tasa_bcv.ultimo_error()["texto"])

    def test_comando_actualizar_tasa(self):
        with mock.patch.object(tasa_bcv, "_bajar", return_value=PAGINA):
            salida = StringIO()
            call_command("actualizar_tasa", stdout=salida)
        self.assertIn("07/12/2026", salida.getvalue())
        self.assertEqual(TasaCambio.objects.get().origen, OrigenTasa.BCV)


class CobrarConTasaTests(TestCase):
    def setUp(self):
        cache.clear()
        self.rec = Usuario.objects.create_user("rec", password="x-clave-larga-1", rol=Rol.RECEPCION)
        self.admin = Usuario.objects.create_superuser("aaron", password="x-clave-larga-1", rol=Rol.ODONTOLOGO)
        self.pac = Paciente.objects.create(nombres="Ana", apellidos="Pérez", cedula="V-1")
        self.hoy = timezone.localdate()
        TasaCambio.objects.create(fecha=self.hoy, euro=D("1013.25437333"))
        self.url = reverse("caja:cobrar", args=[self.pac.pk])

    def cobrar(self, **datos):
        base = {"medio": "pago_movil", "monto": "", "monto_bs": "", "tasa": "", "referencia": "",
                "odontologo": "", "notas": ""}
        base.update(datos)
        return self.client.post(self.url, base)

    def test_el_formulario_trae_la_tasa_euro_del_bcv(self):
        self.client.force_login(self.rec)
        r = self.client.get(self.url)
        self.assertEqual(r.context["form"]["tasa"].value(), D("1013.2544"))
        self.assertTrue(r.context["form"].fields["tasa"].disabled)
        self.assertContains(r, "Tasa oficial del euro del BCV")
        self.assertContains(r, "A cobrar en bolívares")

    def test_divisas_por_tasa_euro_da_los_bolivares(self):
        self.client.force_login(self.rec)
        self.cobrar(monto="30", tasa="1")  # recepción no puede cambiar la tasa del día
        pago = Pago.objects.get()
        self.assertEqual(pago.monto, D("30"))
        self.assertEqual(pago.tasa, D("1013.2544"))
        self.assertEqual(pago.monto_bs, D("30397.63"))

    def test_el_administrador_puede_usar_otra_tasa(self):
        self.client.force_login(self.admin)
        self.cobrar(monto="10", tasa="1000")
        self.assertEqual(Pago.objects.get().monto_bs, D("10000.00"))

    def test_sin_tasa_guardada_se_escribe_a_mano(self):
        TasaCambio.objects.all().delete()
        self.client.force_login(self.rec)
        r = self.client.get(self.url)
        self.assertFalse(r.context["form"].fields["tasa"].disabled)
        self.cobrar(monto="10", tasa="1000")
        self.assertEqual(Pago.objects.get().monto_bs, D("10000.00"))

    def test_con_tasa_vieja_recepcion_puede_escribirla(self):
        TasaCambio.objects.update(fecha=self.hoy - timedelta(days=10))
        self.client.force_login(self.rec)
        r = self.client.get(self.url)
        self.assertFalse(r.context["form"].fields["tasa"].disabled)
        self.assertContains(r, "revisa la de hoy")


class PaginaTasaTests(TestCase):
    def setUp(self):
        cache.clear()
        self.rec = Usuario.objects.create_user("rec", password="x-clave-larga-1", rol=Rol.RECEPCION)
        self.admin = Usuario.objects.create_superuser("aaron", password="x-clave-larga-1", rol=Rol.ODONTOLOGO)
        self.url = reverse("caja:tasa")

    def test_administrador_escribe_la_tasa_como_la_copia_del_bcv(self):
        self.client.force_login(self.admin)
        r = self.client.post(self.url, {"fecha": "2026-12-07", "euro": "1.013,25437333", "dolar": "", "nota": ""})
        self.assertRedirects(r, self.url)
        t = TasaCambio.objects.get()
        self.assertEqual(t.euro, D("1013.25437333"))
        self.assertEqual(t.origen, OrigenTasa.MANUAL)
        self.assertEqual(t.actualizada_por, self.admin)

    def test_administrador_corrige_una_tasa_existente(self):
        TasaCambio.objects.create(fecha=date(2026, 12, 7), euro=D("999"))
        self.client.force_login(self.admin)
        self.client.post(self.url, {"fecha": "2026-12-07", "euro": "1013,25", "dolar": "", "nota": "corregida"})
        t = TasaCambio.objects.get()
        self.assertEqual((t.euro, t.origen), (D("1013.25"), OrigenTasa.MANUAL))

    def test_recepcion_ve_la_tasa_pero_no_la_cambia(self):
        TasaCambio.objects.create(fecha=timezone.localdate(), euro=D("1013.25"))
        self.client.force_login(self.rec)
        r = self.client.get(self.url)
        self.assertContains(r, "013,25")
        self.assertNotContains(r, "Guardar tasa")
        r = self.client.post(self.url, {"fecha": "2026-12-07", "euro": "1", "dolar": "", "nota": ""})
        self.assertEqual(r.status_code, 403)

    def test_traer_ahora_del_bcv(self):
        self.client.force_login(self.rec)
        with mock.patch.object(tasa_bcv, "_bajar", return_value=PAGINA):
            self.client.post(self.url, {"accion": "descargar"})
        self.assertEqual(TasaCambio.objects.get().euro, D("1013.25437333"))

    @override_settings(TASA_BCV_AUTOMATICA=True)
    def test_revision_automatica_como_mucho_cada_media_hora(self):
        with mock.patch.object(tasa_bcv.threading, "Thread") as hilo:
            tasa_bcv.revisar_en_segundo_plano()
            tasa_bcv.revisar_en_segundo_plano()
        self.assertEqual(hilo.call_count, 1)


class BotonCobrarEnCuentaTests(TestCase):
    def test_la_pestana_cuenta_tiene_boton_cobrar(self):
        rec = Usuario.objects.create_user("rec", password="x-clave-larga-1", rol=Rol.RECEPCION)
        pac = Paciente.objects.create(nombres="Ana", apellidos="Pérez", cedula="V-1")
        self.client.force_login(rec)
        r = self.client.get(reverse("caja:cuenta", args=[pac.pk]))
        self.assertContains(r, 'class="boton boton-cobrar"')
