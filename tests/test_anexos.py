import json

from django.test import TestCase
from django.urls import reverse

from apps.clinica import campos_anexos, periodontograma
from datetime import timedelta

from django.utils import timezone

from apps.clinica.models import Anexo, Evolucion, RegistroOdontograma
from apps.cuentas.models import Rol, Usuario
from apps.pacientes.models import Paciente


class Base(TestCase):
    def setUp(self):
        self.odo = Usuario.objects.create_user("doc", password="x-clave-larga-1", rol=Rol.ODONTOLOGO)
        self.rec = Usuario.objects.create_user("rec", password="x-clave-larga-1", rol=Rol.RECEPCION)
        self.pac = Paciente.objects.create(nombres="Ana", apellidos="Pérez", cedula="V-1")
        self.evo = Evolucion.objects.create(paciente=self.pac, profesional=self.odo, texto="Sesión")
        self.client.force_login(self.odo)

    def url(self, nombre, *args):
        return reverse(f"clinica:{nombre}", args=[self.pac.pk, *args])

    def nuevo(self, tipo):
        return self.url("anexo_nuevo", tipo)

    def anexo(self, tipo="cirugia", dias=0, **kw):
        return Anexo.objects.create(paciente=self.pac, profesional=self.odo, tipo=tipo,
                                    fecha=timezone.localdate() - timedelta(days=dias), datos=kw.pop("datos", {}), **kw)


class PermisosTests(Base):
    def test_recepcion_no_ve_ni_crea_anexos(self):
        anexo = self.anexo()
        self.client.force_login(self.rec)
        for url in (self.url("anexos"), self.url("anexo", anexo.pk), self.nuevo("endodoncia")):
            self.assertEqual(self.client.get(url).status_code, 403, url)
        r = self.client.post(self.nuevo("cirugia"), {"procedimiento": "Biopsia"})
        self.assertEqual(r.status_code, 403)
        self.assertEqual(Anexo.objects.count(), 1)

    def test_tipo_desconocido_da_404(self):
        self.assertEqual(self.client.get(self.nuevo("magia")).status_code, 404)


class FormulariosTests(Base):
    def test_todos_los_tipos_abren(self):
        for t in campos_anexos.TIPOS:
            r = self.client.get(self.nuevo(t.clave))
            self.assertEqual(r.status_code, 200, t.clave)
            self.assertContains(r, t.nombre.lower())

    def test_claves_unicas_por_tipo(self):
        for t in campos_anexos.TIPOS:
            claves = [c.clave for s in t.secciones for c in s.campos]
            self.assertEqual(len(claves), len(set(claves)), t.clave)
            self.assertFalse({"diente", "conductos", "periodontograma"} & set(claves))


class EndodonciaTests(Base):
    def datos(self, **extra):
        base = {
            "fecha": "2026-12-04", "diente": "36", "dolor": "si", "dolor_detalle": "Al tomar frío", "dolor_intensidad": "8",
            "dolor_desencadenantes": ["Frío", "Al acostarse"], "prueba_frio": campos_anexos.RESPUESTA_TERMICA[2],
            "dx_pulpar": "Pulpitis irreversible sintomática", "dx_periapical": "Periodontitis apical sintomática",
            "etapas": ["Acceso", "Conductometría"],
            "conducto-0-nombre": "MV", "conducto-0-long_trabajo": "21,5", "conducto-0-metodo": "Localizador",
            "conducto-1-nombre": "DV", "conducto-1-long_trabajo": "21",
            "conducto-2-nombre": "", "conducto-2-long_trabajo": "",
        }
        base.update(extra)
        return base

    def test_guarda_campos_varias_y_conductos(self):
        r = self.client.post(self.nuevo("endodoncia"), self.datos())
        anexo = Anexo.objects.get()
        self.assertRedirects(r, self.url("anexo", anexo.pk))
        self.assertEqual(anexo.diente, 36)
        self.assertEqual(anexo.titulo, "Endodoncia · 36")
        self.assertEqual(anexo.datos["dolor_desencadenantes"], ["Frío", "Al acostarse"])
        self.assertEqual(anexo.datos["dolor_intensidad"], "8")
        self.assertEqual(anexo.conductos, [
            {"nombre": "MV", "long_trabajo": "21.5", "metodo": "Localizador"},
            {"nombre": "DV", "long_trabajo": "21"},
        ])
        self.assertNotIn("diente", anexo.datos)
        pagina = self.client.get(self.url("anexo", anexo.pk))
        self.assertContains(pagina, "Pulpitis irreversible sintomática")
        self.assertContains(pagina, "Frío, Al acostarse")
        self.assertContains(pagina, "21.5")

    def test_diente_obligatorio(self):
        r = self.client.post(self.nuevo("endodoncia"), self.datos(diente=""))
        self.assertEqual(r.status_code, 200)
        self.assertFalse(Anexo.objects.exists())

    def test_longitud_invalida_no_guarda(self):
        r = self.client.post(self.nuevo("endodoncia"), self.datos(**{"conducto-0-long_trabajo": "abc"}))
        self.assertContains(r, "no es un número")
        self.assertFalse(Anexo.objects.exists())

    def test_siguiente_sesion_parte_del_anterior_del_mismo_diente(self):
        self.client.post(self.nuevo("endodoncia"), self.datos())
        r = self.client.get(self.nuevo("endodoncia") + "?diente=36")
        self.assertContains(r, "Vienen llenos")
        self.assertContains(r, "Actualizar anexo de endodoncia")
        self.assertContains(r, 'value="21.5"')
        form = r.context["form"]
        self.assertEqual(form.initial.get("dx_pulpar"), "Pulpitis irreversible sintomática")
        self.assertEqual(form.initial.get("etapas"), ["Acceso", "Conductometría"])  # trae todo
        otro = self.client.get(self.nuevo("endodoncia") + "?diente=11")
        self.assertNotContains(otro, "Vienen llenos")


class PeriodontogramaTests(Base):
    def perio(self):
        p = periodontograma.vacio()
        d16 = p["dientes"]["16"]
        d16["v"]["ps"] = [5, 3, 6]
        d16["v"]["mg"] = [1, 0, 2]
        d16["v"]["sangrado"] = [True, False, True]
        d16["movilidad"] = 1
        d16["pronostico"] = "C"
        d16["furca"]["v"] = 2
        p["dientes"]["18"]["estado"] = "ausente"
        p["dientes"]["18"]["v"]["ps"] = [9, 9, 9]  # de un ausente no se guarda nada
        return p

    def test_limpiar_valida_rangos(self):
        p = periodontograma.vacio()
        p["dientes"]["11"]["v"]["ps"] = [20, None, None]
        with self.assertRaises(ValueError):
            periodontograma.limpiar(json.dumps(p))
        with self.assertRaises(ValueError):
            periodontograma.limpiar("{no es json")
        p["dientes"]["11"]["v"]["ps"] = [3, None, None]
        p["dientes"]["11"]["pronostico"] = "X"
        with self.assertRaises(ValueError):
            periodontograma.limpiar(json.dumps(p))
        p["dientes"]["11"]["pronostico"] = None
        p["dientes"]["11"]["v"]["ps"] = [3, None, None]
        p["dientes"]["99"] = {"estado": "presente"}
        limpio = periodontograma.limpiar(json.dumps(p))
        self.assertNotIn("99", limpio["dientes"])
        self.assertEqual(limpio["dientes"]["11"]["v"]["ps"], [3, None, None])

    def test_furcas_por_diente(self):
        self.assertEqual(periodontograma.furcas_de(16), ("v", "m", "d"))
        self.assertEqual(periodontograma.furcas_de(36), ("v", "l"))
        self.assertEqual(periodontograma.furcas_de(14), ("m", "d"))
        self.assertEqual(periodontograma.furcas_de(11), ())

    def test_guardar_y_resumen(self):
        r = self.client.post(self.nuevo("periodoncia"), {
            "fecha": "2026-12-04", "periodontograma": json.dumps(self.perio()), "momento": "Examen inicial",
            "condicion": "Periodontitis", "cuadrantes": ["Cuadrante 1"],
        })
        anexo = Anexo.objects.get()
        self.assertRedirects(r, self.url("anexo", anexo.pk))
        d18 = anexo.periodontograma["dientes"]["18"]
        self.assertEqual(d18["estado"], "ausente")
        self.assertEqual(d18["v"]["ps"], [None, None, None])
        res = periodontograma.resumen(anexo.periodontograma)
        self.assertEqual(res["presentes"], 31)
        self.assertEqual(res["sitios"], 31 * 6)
        self.assertEqual(res["ps_4_5"], 1)
        self.assertEqual(res["ps_6"], 1)
        self.assertEqual(res["nic_max"], 8)  # 6 + 2
        self.assertEqual(res["nic_interproximal_max"], 8)
        self.assertEqual(res["estadio_sugerido"], "III o IV")
        self.assertEqual(res["movilidad"], ["16 (grado 1)"])
        self.assertEqual(res["furcas"], ["16V (grado 2)"])
        self.assertEqual(res["pronosticos"], ["cuestionable: 16"])
        pagina = self.client.get(self.url("anexo", anexo.pk))
        self.assertContains(pagina, "Sangrado al sondaje")
        self.assertContains(pagina, "estadio III o IV")

    def test_json_danado_no_guarda(self):
        r = self.client.post(self.nuevo("periodoncia"), {"fecha": "2026-12-04", "periodontograma": "{roto"})
        self.assertContains(r, "dañado")
        self.assertFalse(Anexo.objects.exists())

    def test_parte_de_ausentes_e_implantes_del_odontograma(self):
        RegistroOdontograma.objects.create(paciente=self.pac, diente=46, hallazgo="Ausente")
        RegistroOdontograma.objects.create(paciente=self.pac, diente=36, hallazgo="Implante")
        r = self.client.get(self.nuevo("periodoncia"))
        inicial = r.context["form"].perio_json()
        self.assertEqual(inicial["dientes"]["46"]["estado"], "ausente")
        self.assertEqual(inicial["dientes"]["36"]["estado"], "implante")

    def test_actualizar_trae_todo_el_periodontograma(self):
        self.client.post(self.nuevo("periodoncia"), {"fecha": "2026-12-04", "periodontograma": json.dumps(self.perio()),
                                                    "condicion": "Periodontitis"})
        r = self.client.get(self.nuevo("periodoncia"))
        inicial = r.context["form"].perio_json()
        self.assertEqual(inicial["dientes"]["18"]["estado"], "ausente")
        self.assertEqual(inicial["dientes"]["16"]["v"]["ps"], [5, 3, 6])
        self.assertEqual(r.context["form"].initial.get("condicion"), "Periodontitis")


class EvolucionesTests(Base):
    def post_evolucion(self, **extra):
        datos = {"fecha": timezone.localtime().strftime("%Y-%m-%dT%H:%M"), "texto": "Control"}
        datos.update(extra)
        return self.client.post(self.url("evoluciones"), datos)

    def test_la_evolucion_ya_no_agrega_anexos(self):
        r = self.client.get(self.url("evoluciones"))
        self.assertNotContains(r, "Agregar anexo")
        self.assertNotContains(r, "Anexo de especialidad")
        self.assertNotContains(r, "Anexos de la ficha")  # sin anexos no hay nada que corroborar

    def test_hay_que_corroborar_los_anexos_vigentes(self):
        viejo = self.anexo("endodoncia", dias=30, diente=36)
        endo = self.anexo("endodoncia", dias=10, diente=36)
        orto = self.anexo("ortodoncia_control", dias=20)
        r = self.client.get(self.url("evoluciones"))
        self.assertContains(r, "Anexos de la ficha")
        self.assertEqual([a.pk for a in r.context["form"].anexos_vigentes], [endo.pk, orto.pk])
        r = self.post_evolucion(revisar_anexos=[endo.pk])
        self.assertContains(r, "Corrobora que estos anexos siguen al día")
        self.assertContains(r, "Ortodoncia: control")
        self.assertEqual(Evolucion.objects.count(), 1)
        r = self.post_evolucion(revisar_anexos=[endo.pk, orto.pk])
        self.assertRedirects(r, self.url("evoluciones"))
        evo = Evolucion.objects.latest("creado_en")
        self.assertEqual(set(evo.anexos_revisados.all()), {endo, orto})
        self.assertNotIn(viejo, evo.anexos_revisados.all())
        pagina = self.client.get(self.url("evoluciones"))
        self.assertContains(pagina, "Anexos corroborados")

    def test_anexo_actualizado_hoy_cuenta_como_revisado(self):
        viejo = self.anexo("cirugia", dias=5)
        nuevo = self.anexo("cirugia", dias=0)  # actualizado en otra pestaña durante la sesión
        r = self.post_evolucion(revisar_anexos=[viejo.pk])
        self.assertRedirects(r, self.url("evoluciones"))
        self.assertEqual(list(Evolucion.objects.latest("creado_en").anexos_revisados.all()), [nuevo])

    def test_actualizar_crea_version_nueva(self):
        viejo = self.anexo("endodoncia", dias=3, diente=36, datos={"dx_pulpar": "Necrosis pulpar"})
        r = self.client.post(self.nuevo("endodoncia") + "?diente=36&volver=evoluciones",
                             {"fecha": "2026-12-04", "diente": "36", "dx_pulpar": "Necrosis pulpar"})
        self.assertRedirects(r, self.url("evoluciones") + "#anexos-ficha", fetch_redirect_response=False)
        self.assertEqual(Anexo.vigentes_de(self.pac)[0].fecha.isoformat(), "2026-12-04")
        self.assertTrue(viejo.reemplazado)
        pagina = self.client.get(self.url("anexo", viejo.pk))
        self.assertContains(pagina, "esta es una versión anterior")
        self.assertContains(pagina, "Historial de cambios")
        lista = self.client.get(self.url("anexos"))
        self.assertEqual(len(lista.context["anexos"]), 1)  # un solo renglón por anexo
        self.assertContains(lista, "Necrosis pulpar")  # el resumen ya no sale vacío

    def test_anular_anexo_y_filtrar_por_especialidad(self):
        endo = self.anexo("endodoncia", diente=36, datos={"dx_pulpar": "Necrosis pulpar"})
        self.anexo("ortodoncia_control", datos={"avance": "Cierre de espacios"})
        r = self.client.get(self.url("anexos") + "?especialidad=endodoncia")
        self.assertContains(r, "Necrosis pulpar")
        self.assertNotContains(r, "Cierre de espacios")
        sin_dx = self.anexo("cirugia", datos={"dientes": "38 y 48", "indicacion": "Pericoronitis"})
        self.assertEqual(sin_dx.resumen(), "38 y 48 · Pericoronitis")
        self.client.post(self.url("anexo_anular", endo.pk), {"motivo": "Diente equivocado"})
        endo.refresh_from_db()
        self.assertTrue(endo.anulado)
        self.assertEqual([a.tipo for a in Anexo.vigentes_de(self.pac)], ["ortodoncia_control", "cirugia"])
        with self.assertRaises(Exception):
            endo.delete()


class FechaPorDefectoTests(Base):
    def test_fecha_viene_con_hoy_en_formato_del_navegador(self):
        hoy = timezone.localdate().isoformat()  # <input type="date"> solo acepta AAAA-MM-DD
        r = self.client.get(self.nuevo("cirugia"))
        self.assertContains(r, f'name="fecha" value="{hoy}"')
        r = self.client.get(self.url("examen_nuevo"))
        self.assertContains(r, f'name="fecha" value="{hoy}"')
