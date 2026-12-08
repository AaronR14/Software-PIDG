"""Odontograma con dientes realistas: dibujo, panel del diente, botones y línea de tiempo."""

from datetime import timedelta
from decimal import Decimal

from django.urls import reverse
from django.utils import timezone

from apps.clinica import dientes, odontograma
from apps.clinica.models import (
    Anexo, Evolucion, HallazgoOdontograma, ItemPlan, PlanTratamiento, Prestacion, RegistroOdontograma,
)

from .test_ficha_clinica import Base


class DibujoTests(Base):
    def test_cada_diente_tiene_vista_vestibular_y_oclusal(self):
        svg = odontograma.svg("permanente", [])
        self.assertEqual(svg.count('class="vestibular"'), 32)
        self.assertEqual(svg.count('class="vista-oclusal"'), 32)
        self.assertEqual(svg.count('class="encia"'), 2)
        # En la mixta los temporales también tienen su vista de frente, con corona y raíces de temporal.
        mixta = odontograma.svg("mixta", [])
        self.assertEqual(mixta.count('class="vestibular"'), 52)
        self.assertEqual(mixta.count('class="encia"'), 4)
        self.assertEqual(mixta.count("-leche)"), 40)  # 20 temporales: corona y cara oclusal blancas
        self.assertEqual(mixta.count('class="vista-oclusal"'), 52)

    def test_formas_por_tipo_de_diente(self):
        self.assertEqual(dientes.forma(16).raices, 3)
        self.assertEqual(dientes.forma(36).raices, 2)
        self.assertEqual(dientes.forma(13).borde, "canino")
        self.assertLess(dientes.forma(41).ancho, dientes.forma(11).ancho)
        self.assertLess(dientes.forma(55).ancho, dientes.forma(16).ancho)
        for d in list(range(11, 19)) + list(range(51, 56)) + list(range(81, 86)):
            self.assertTrue(dientes.corona(dientes.forma(d)).startswith("M"))

    def test_nombre_del_diente(self):
        self.assertEqual(odontograma.nombre_diente(16), "Primer molar superior derecho")
        self.assertEqual(odontograma.nombre_diente(31), "Incisivo central inferior izquierdo")
        self.assertEqual(odontograma.nombre_diente(65), "Segundo molar superior izquierdo (temporal)")

    def test_endodoncia_implante_y_ausente_se_dibujan_en_el_diente(self):
        self.assertEqual(HallazgoOdontograma.objects.get(nombre="Endodoncia").simbolo, "conducto")
        self.assertEqual(HallazgoOdontograma.objects.get(nombre="Implante").simbolo, "implante")
        self.assertEqual(HallazgoOdontograma.objects.get(nombre="Ausente").simbolo, "ausente")
        regs = [RegistroOdontograma(diente=46, tipo="existente", hallazgo="Endodoncia"),
                RegistroOdontograma(diente=36, tipo="existente", hallazgo="Implante"),
                RegistroOdontograma(diente=18, tipo="existente", hallazgo="Ausente")]
        res = odontograma.resumen_por_diente(regs)
        self.assertEqual(res[46]["conducto"], odontograma.COLORES["existente"])
        self.assertEqual(res[36]["implante"], odontograma.COLORES["existente"])
        self.assertTrue(res[18]["ausente"] and res[18]["x"])
        svg = odontograma.svg("permanente", regs)
        self.assertEqual(svg.count('class="implante"'), 1)
        self.assertIn('class="diente ausente" data-diente="18"', svg)

    def test_implante_despues_de_ausente_ya_no_se_ve_tenue(self):
        regs = [RegistroOdontograma(diente=36, tipo="existente", hallazgo="Ausente"),
                RegistroOdontograma(diente=36, tipo="realizado", hallazgo="Implante")]
        self.assertIsNone(odontograma.resumen_por_diente(regs)[36]["ausente"])


class PanelDienteTests(Base):
    def test_tocar_un_diente_abre_su_panel(self):
        RegistroOdontograma.objects.create(paciente=self.pac, diente=16, caras="MO", hallazgo="Caries", creado_por=self.odo)
        r = self.client.get(self.url("odontograma"), {"diente": "16", "parcial": "1"})
        self.assertContains(r, "Primer molar superior derecho")
        self.assertContains(r, 'class="diente-grande"')
        self.assertContains(r, 'id="registrar"')
        self.assertContains(r, "Caries")
        self.assertNotContains(r, "<html")
        # Sin ?parcial la página completa llega con el panel ya puesto.
        r = self.client.get(self.url("odontograma"), {"diente": "16"})
        self.assertContains(r, 'class="panel-diente-contenido" data-diente="16"')

    def test_botones_de_caras_segun_el_cuadrante(self):
        r = self.client.get(self.url("odontograma"), {"diente": "26", "parcial": "1"})
        pad = r.context["pad"]
        self.assertEqual([c for c, _ in pad[1]], ["M", "O", "D"])  # lado izquierdo: mesial a la izquierda
        self.assertEqual(pad[2][1], ("L", "Palatino"))
        r = self.client.get(self.url("odontograma"), {"diente": "41", "parcial": "1"})
        self.assertEqual(r.context["pad"][1][1], ("O", "Incisal"))
        self.assertEqual(r.context["pad"][0][1], ("L", "Lingual"))

    def test_registrar_con_los_botones_vuelve_al_mismo_diente(self):
        r = self.client.post(self.url("odontograma"), {"diente": "36", "caras_marcadas": ["M", "O"],
                                                         "tipo": "diagnostico", "hallazgo": "Caries"})
        self.assertRedirects(r, self.url("odontograma") + "?denticion=permanente&diente=36",
                             fetch_redirect_response=False)
        self.assertEqual(RegistroOdontograma.objects.get().caras, "MO")

    def test_error_al_registrar_deja_el_panel_abierto(self):
        r = self.client.post(self.url("odontograma"), {"diente": "36", "tipo": "diagnostico", "hallazgo": "otro"})
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, 'class="panel-diente-contenido" data-diente="36"')
        self.assertContains(r, "Escribe el hallazgo.")

    def test_anular_desde_el_panel_vuelve_al_diente(self):
        reg = RegistroOdontograma.objects.create(paciente=self.pac, diente=21, hallazgo="Caries", creado_por=self.odo)
        r = self.client.post(reverse("clinica:odontograma_anular", args=[self.pac.pk, reg.pk]) + "?diente=21",
                             {"motivo": "Error"})
        self.assertEqual(r["Location"], self.url("odontograma") + "?diente=21")

    def test_panel_junta_plan_evoluciones_anexos_y_periodoncia(self):
        resina = Prestacion.objects.create(nombre="Resina", precio=Decimal("40"))
        plan = PlanTratamiento.objects.create(paciente=self.pac)
        item = ItemPlan.objects.create(plan=plan, prestacion=resina, diente=16, caras="O")
        ItemPlan.objects.create(plan=plan, prestacion=resina, diente=17, caras="O")
        evo = Evolucion.objects.create(paciente=self.pac, profesional=self.odo, texto="Resina en el 16")
        evo.marcar_items([item], self.odo)
        Anexo.objects.create(paciente=self.pac, profesional=self.odo, tipo="endodoncia", diente=16,
                             datos={"dx_pulpar": "Pulpitis irreversible"})
        Anexo.objects.create(paciente=self.pac, profesional=self.odo, tipo="periodoncia", datos={"periodontograma": {
            "dientes": {"16": {"estado": "presente", "movilidad": 1, "v": {"ps": [3, 4, 5], "sangrado": [True, False, False]},
                               "l": {"ps": [2, 2, 3]}}}}})
        r = self.client.get(self.url("odontograma"), {"diente": "16", "parcial": "1"})
        self.assertEqual([i.diente for i in r.context["items"]], [16])
        self.assertEqual(list(r.context["evoluciones"]), [evo])
        self.assertEqual([a.tipo for a in r.context["anexos"]], ["endodoncia"])
        self.assertEqual(r.context["perio"]["filas"][0]["ps"], [3, 4, 5])
        self.assertEqual(r.context["perio"]["filas"][1]["nombre"], "Palatino")
        self.assertContains(r, "Movilidad <b>1</b>")
        self.assertContains(r, 'class="perio-punto sangrado"')

    def test_diente_fuera_de_la_denticion_no_abre_panel(self):
        r = self.client.get(self.url("odontograma"), {"diente": "55"})
        self.assertIsNone(r.context["panel_html"])


class LineaDeTiempoTests(Base):
    def test_dias_con_cambios_y_navegacion(self):
        ahora = timezone.now()
        viejo = RegistroOdontograma.objects.create(paciente=self.pac, diente=11, hallazgo="Caries", creado_por=self.odo)
        RegistroOdontograma.objects.filter(pk=viejo.pk).update(creado_en=ahora - timedelta(days=10))
        medio = RegistroOdontograma.objects.create(paciente=self.pac, diente=12, hallazgo="Caries", creado_por=self.odo)
        RegistroOdontograma.objects.filter(pk=medio.pk).update(creado_en=ahora - timedelta(days=5))
        r = self.client.get(self.url("odontograma"))
        dias = [x["dia"] for x in r.context["linea"]]
        self.assertEqual(len(dias), 2)
        self.assertEqual(r.context["dia_anterior"], dias[-1])
        r = self.client.get(self.url("odontograma"), {"dia": dias[0].isoformat()})
        self.assertIsNone(r.context["dia_anterior"])
        self.assertEqual(r.context["dia_siguiente"], dias[1])
        self.assertEqual([x.diente for x in r.context["cambios_del_dia"]], [11])
        self.assertContains(r, "Volver a hoy")

    def test_en_una_fecha_pasada_el_panel_es_solo_consulta(self):
        ayer = timezone.now() - timedelta(days=1)
        reg = RegistroOdontograma.objects.create(paciente=self.pac, diente=11, hallazgo="Caries", creado_por=self.odo)
        RegistroOdontograma.objects.filter(pk=reg.pk).update(creado_en=ayer)
        r = self.client.get(self.url("odontograma"), {"diente": "11", "dia": timezone.localdate(ayer).isoformat(),
                                                       "parcial": "1"})
        self.assertNotContains(r, 'id="registrar"')
        self.assertContains(r, "como estaba el")
        self.assertContains(r, "Caries")


class CaraCervicalTests(Base):
    def test_registrar_caries_cervical_y_dibujarla_de_frente(self):
        r = self.client.post(self.url("odontograma"), {"diente": "13", "caras_marcadas": ["C"],
                                                         "tipo": "diagnostico", "hallazgo": "Caries"})
        self.assertEqual(r.status_code, 302)
        reg = RegistroOdontograma.objects.get()
        self.assertEqual(reg.caras, "C")
        estado = odontograma.resumen_por_diente([reg])[13]
        self.assertEqual(estado["caras"], {"C": odontograma.COLORES["diagnostico"]})
        svg = odontograma.svg("permanente", [reg])
        self.assertIn('data-cara="C" fill="#d92d20"', svg)
        # El diente completo sigue siendo las cinco caras de siempre (sin la cervical).
        completo = odontograma.resumen_por_diente([RegistroOdontograma(diente=11, hallazgo="Caries")])[11]
        self.assertEqual(set(completo["caras"]), set("MODVL"))

    def test_boton_cervical_junto_a_vestibular(self):
        r = self.client.get(self.url("odontograma"), {"diente": "16", "parcial": "1"})
        self.assertEqual(r.context["pad"][0], [("", ""), ("V", "Vestibular"), ("C", "Cervical")])
        r = self.client.get(self.url("odontograma"), {"diente": "36", "parcial": "1"})
        self.assertEqual(r.context["pad"][2], [("", ""), ("V", "Vestibular"), ("C", "Cervical")])


class PerioEnElPanelTests(Base):
    def test_se_ve_aunque_solo_tenga_placa_o_furca(self):
        from apps.clinica import periodontograma
        datos = periodontograma.vacio()
        datos["dientes"]["18"]["v"]["placa"] = [True, False, False]
        datos["dientes"]["18"]["furca"]["v"] = 1
        Anexo.objects.create(paciente=self.pac, profesional=self.odo, tipo="periodoncia",
                             datos={"periodontograma": datos})
        r = self.client.get(self.url("odontograma"), {"diente": "18", "parcial": "1"})
        self.assertTrue(r.context["perio"]["hay_algo"])
        self.assertContains(r, "Furca V grado 1")
        self.assertContains(r, 'class="perio-punto placa"')
        # Un diente sin nada anotado lo dice en vez de esconder la sección.
        r = self.client.get(self.url("odontograma"), {"diente": "17", "parcial": "1"})
        self.assertContains(r, "no tiene datos de este diente")
