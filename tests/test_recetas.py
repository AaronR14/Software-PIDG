import base64
from datetime import date
from io import BytesIO

from django.core.exceptions import ValidationError
from django.test import TestCase
from django.urls import reverse
from PIL import Image, ImageDraw

from apps.clinica.models import Antecedentes, Evolucion
from apps.cuentas.models import Rol, Usuario
from apps.pacientes.models import Paciente
from apps.recetas import alergias, pdf
from apps.recetas.models import ItemRecipe, Medicamento, PlantillaIndicaciones, Recipe
from apps.recetas.numeros import en_letras


def trazo():
    img = Image.new("RGBA", (600, 200), (0, 0, 0, 0))
    ImageDraw.Draw(img).line([(40, 150), (200, 60), (380, 140), (560, 50)], fill=(20, 30, 40, 255), width=4)
    b = BytesIO()
    img.save(b, format="PNG")
    return "data:image/png;base64," + base64.b64encode(b.getvalue()).decode()


def fila(n, medicamento="", presentacion="", cantidad="", indicacion=""):
    return {f"med-{n}-medicamento": medicamento, f"med-{n}-presentacion": presentacion,
            f"med-{n}-cantidad": cantidad, f"med-{n}-indicacion": indicacion}


class Base(TestCase):
    def setUp(self):
        self.odo = Usuario.objects.create_user("doc", password="x-clave-larga-1", rol=Rol.ODONTOLOGO,
                                               first_name="Aaron", last_name="Palacios", cov="12345", mpps="67890",
                                               especialidad="Endodoncista", cedula_identidad="V-12.345.678")
        self.rec = Usuario.objects.create_user("rec", password="x-clave-larga-1", rol=Rol.RECEPCION)
        self.pac = Paciente.objects.create(nombres="Ana", apellidos="Pérez", cedula="V-1",
                                           fecha_nacimiento=date(1990, 5, 1))
        self.client.force_login(self.odo)
        self.url = reverse("recetas:recipe_nuevo", args=[self.pac.pk])

    def datos(self, filas=(), **kw):
        d = {"med-TOTAL_FORMS": "8", "med-INITIAL_FORMS": "0", "med-MIN_NUM_FORMS": "0", "med-MAX_NUM_FORMS": "8",
             "profesional": self.odo.pk, "indicaciones": "", "plantilla": ""}
        for n in range(8):
            d.update(fila(n))
        for n, f in enumerate(filas):
            d.update(fila(n, *f))
        d.update(kw)
        return d


class DatosInicialesTests(TestCase):
    def test_lista_inicial(self):
        self.assertTrue(Medicamento.objects.filter(nombre="Amoxicilina 500 mg", cantidad=21).exists())
        self.assertGreaterEqual(Medicamento.objects.count(), 10)
        nombres = set(PlantillaIndicaciones.objects.values_list("nombre", flat=True))
        self.assertIn("Exodoncia (extracción)", nombres)
        self.assertIn("Endodoncia", nombres)
        self.assertIn("Blanqueamiento dental", nombres)

    def test_en_letras(self):
        self.assertEqual(en_letras(21), "veintiuno")
        self.assertEqual(en_letras(45), "cuarenta y cinco")
        self.assertEqual(en_letras(100), "cien")
        self.assertEqual(en_letras(250), "doscientos cincuenta")


class AlergiasTests(Base):
    def test_familias_y_coincidencias(self):
        meds = ["Amoxicilina 500 mg", "Ibuprofeno 400 mg", "Clindamicina 300 mg"]
        self.assertEqual([m for m, _ in alergias.choques("Penicilina", meds)], ["Amoxicilina 500 mg"])
        self.assertEqual([m for m, _ in alergias.choques("AINES (aspirina)", meds)], ["Ibuprofeno 400 mg"])
        self.assertEqual([m for m, _ in alergias.choques("Clindamicina", meds)], ["Clindamicina 300 mg"])
        self.assertEqual(alergias.choques("Látex", meds), [])

    def test_estado_de_alergias(self):
        self.assertEqual(alergias.alergias_de(self.pac), ("", ""))
        Antecedentes.objects.create(paciente=self.pac, datos={"alergias": "no"})
        self.assertEqual(alergias.alergias_de(self.pac)[0], "no")


class RecipeTests(Base):
    def test_pantalla_muestra_alergia_y_lista(self):
        Antecedentes.objects.create(paciente=self.pac, datos={"alergias": "si", "alergias_detalle": "Penicilina",
                                                              "medicamentos": "Losartán 50 mg"})
        r = self.client.get(self.url)
        self.assertContains(r, "Penicilina")
        self.assertContains(r, "Losartán 50 mg")
        self.assertContains(r, "Amoxicilina 500 mg")  # en la lista para autocompletar

    def test_emitir_recipe(self):
        Antecedentes.objects.create(paciente=self.pac, datos={"alergias": "no"})
        plantilla = PlantillaIndicaciones.objects.get(nombre="Exodoncia (extracción)")
        r = self.client.post(self.url, self.datos(
            [("Amoxicilina 500 mg", "cápsulas", "21", "1 cápsula cada 8 horas por 7 días"),
             ("Ibuprofeno 400 mg", "tabletas", "12", "1 tableta cada 8 horas")],
            plantilla=plantilla.pk, indicaciones=plantilla.texto))
        recipe = Recipe.objects.get()
        self.assertRedirects(r, reverse("recetas:recipe", args=[self.pac.pk, recipe.pk]))
        self.assertEqual(recipe.items.count(), 2)
        self.assertEqual(recipe.titulo_indicaciones, "Exodoncia (extracción)")
        self.assertEqual(recipe.datos_profesional["cov"], "12345")
        self.assertEqual(recipe.alergias, "No refiere alergias")
        self.assertEqual(Medicamento.objects.get(nombre="Amoxicilina 500 mg").usos, 1)

    def test_medicamento_nuevo_entra_a_la_lista(self):
        Antecedentes.objects.create(paciente=self.pac, datos={"alergias": "no"})
        self.client.post(self.url, self.datos([("Dexketoprofeno 25 mg", "tabletas", "6", "1 cada 8 horas")]))
        m = Medicamento.objects.get(nombre="Dexketoprofeno 25 mg")
        self.assertEqual((m.cantidad, m.usos), (6, 1))

    def test_solo_indicaciones(self):
        Antecedentes.objects.create(paciente=self.pac, datos={"alergias": "no"})
        self.client.post(self.url, self.datos(indicaciones="- No comer por 2 horas"))
        self.assertEqual(Recipe.objects.get().items.count(), 0)

    def test_vacio_no_se_emite(self):
        Antecedentes.objects.create(paciente=self.pac, datos={"alergias": "no"})
        r = self.client.post(self.url, self.datos())
        self.assertContains(r, "al menos un medicamento")
        self.assertFalse(Recipe.objects.exists())

    def test_fila_incompleta(self):
        Antecedentes.objects.create(paciente=self.pac, datos={"alergias": "no"})
        r = self.client.post(self.url, self.datos([("Amoxicilina 500 mg", "", "", "")]))
        self.assertContains(r, "Indica la cantidad")
        self.assertFalse(Recipe.objects.exists())

    def test_sin_dato_de_alergias_pide_confirmar(self):
        datos = self.datos([("Ibuprofeno 400 mg", "tabletas", "12", "1 cada 8 horas")])
        r = self.client.post(self.url, datos)
        self.assertContains(r, "confirma que lo revisaste")
        self.assertFalse(Recipe.objects.exists())
        self.client.post(self.url, {**datos, "alergias_revisadas": "on"})
        self.assertEqual(Recipe.objects.get().alergias, "Sin dato en la ficha")

    def test_choque_con_alergia_pide_confirmacion_extra(self):
        Antecedentes.objects.create(paciente=self.pac, datos={"alergias": "si", "alergias_detalle": "Penicilina"})
        datos = self.datos([("Amoxicilina 500 mg", "cápsulas", "21", "1 cada 8 horas")], alergias_revisadas="on")
        r = self.client.post(self.url, datos)
        self.assertContains(r, "misma familia que la alergia")
        self.assertFalse(Recipe.objects.exists())
        self.client.post(self.url, {**datos, "confirmo_choque": "1"})
        self.assertEqual(Recipe.objects.get().alergias, "Sí: Penicilina")

    def test_desde_evolucion_sugiere_plantilla(self):
        evo = Evolucion.objects.create(paciente=self.pac, profesional=self.odo, texto="Exodoncia del 38 sin complicaciones")
        r = self.client.get(self.url + f"?evolucion={evo.pk}")
        self.assertContains(r, "Muerda la gasa")
        Antecedentes.objects.create(paciente=self.pac, datos={"alergias": "no"})
        self.client.post(self.url, self.datos(indicaciones="- Hielo", evolucion=evo.pk))
        self.assertEqual(Recipe.objects.get().evolucion, evo)
        self.assertContains(self.client.get(reverse("clinica:evoluciones", args=[self.pac.pk])), "Récipe N.º")

    def test_recepcion_no_entra(self):
        self.client.force_login(self.rec)
        self.assertEqual(self.client.get(self.url).status_code, 403)
        self.assertEqual(self.client.get(reverse("recetas:recipes", args=[self.pac.pk])).status_code, 403)


class InmutableTests(Base):
    def setUp(self):
        super().setUp()
        self.r = Recipe.objects.create(paciente=self.pac, profesional=self.odo, indicaciones="- Reposo")
        ItemRecipe.objects.create(recipe=self.r, medicamento="Amoxicilina 500 mg", presentacion="cápsulas",
                                  cantidad=21, indicacion="1 cada 8 horas")

    def test_no_se_edita_ni_se_borra(self):
        self.r.indicaciones = "otra"
        with self.assertRaises(ValidationError):
            self.r.save()
        with self.assertRaises(ValidationError):
            self.r.delete()
        with self.assertRaises(ValidationError):
            self.r.items.first().save()

    def test_anular_con_motivo(self):
        url = reverse("recetas:anular", args=[self.pac.pk, self.r.pk])
        self.client.post(url, {"motivo": ""})
        self.r.refresh_from_db()
        self.assertFalse(self.r.anulado)
        self.client.post(url, {"motivo": "Dosis equivocada"})
        self.r.refresh_from_db()
        self.assertTrue(self.r.anulado)
        self.assertContains(self.client.get(reverse("recetas:recipe", args=[self.pac.pk, self.r.pk])), "Dosis equivocada")

    def test_datos_del_odontologo_quedan_copiados(self):
        self.odo.cov = "99999"
        self.odo.save()
        self.r.refresh_from_db()
        self.assertEqual(self.r.datos_profesional["cov"], "12345")

    def test_pdf_en_ambos_formatos(self):
        for formato in ("media_carta", "carta"):
            r = self.client.get(reverse("recetas:pdf", args=[self.pac.pk, self.r.pk, formato]))
            self.assertEqual(r.status_code, 200)
            self.assertEqual(r["Content-Type"], "application/pdf")
            self.assertTrue(r.content.startswith(b"%PDF"))
        self.assertEqual(self.client.get(reverse("recetas:pdf", args=[self.pac.pk, self.r.pk, "otro"])).status_code, 404)

    def test_pdf_solo_indicaciones_y_anulado(self):
        solo = Recipe.objects.create(paciente=self.pac, profesional=self.odo, indicaciones="Texto\n- uno")
        self.assertTrue(pdf.generar(solo).startswith(b"%PDF"))
        solo.anular(self.odo, "error")
        self.assertTrue(pdf.generar(solo, "carta").startswith(b"%PDF"))


class MisDatosTests(Base):
    def test_guardar_datos_y_firma(self):
        url = reverse("recetas:mis_datos")
        r = self.client.post(url, {"prefijo": "Od.", "first_name": "Aaron", "last_name": "Palacios",
                                   "especialidad": "", "cedula_identidad": "V-1", "cov": "111", "mpps": "222",
                                   "trazo": trazo()})
        self.assertRedirects(r, url)
        self.odo.refresh_from_db()
        self.assertEqual((self.odo.cov, self.odo.mpps), ("111", "222"))
        self.assertTrue(self.odo.firma_recipe)
        self.assertEqual(self.odo.faltan_datos_recipe, [])
        recipe = Recipe.objects.create(paciente=self.pac, profesional=self.odo, indicaciones="x")
        self.assertTrue(recipe.firma_profesional)
        self.assertEqual(recipe.datos_profesional["nombre"], "Od. Aaron Palacios")

    def test_sin_firma_no_bloquea(self):
        r = self.client.post(reverse("recetas:mis_datos"), {"prefijo": "Dra.", "first_name": "A", "last_name": "B",
                                                            "cov": "1", "mpps": "2"})
        self.assertEqual(r.status_code, 302)

    def test_listas_editables(self):
        self.assertEqual(self.client.get(reverse("recetas:medicamentos")).status_code, 200)
        self.client.post(reverse("recetas:medicamento_nuevo"), {"nombre": "Prueba 1 mg", "activo": "on"})
        self.assertTrue(Medicamento.objects.filter(nombre="Prueba 1 mg").exists())
        p = PlantillaIndicaciones.objects.first()
        self.client.post(reverse("recetas:plantilla_editar", args=[p.pk]), {"nombre": p.nombre, "texto": "- Nuevo",
                                                                           "activo": "on"})
        p.refresh_from_db()
        self.assertEqual(p.texto, "- Nuevo")
