"""Órdenes de exámenes de laboratorio clínico: como un récipe."""

from datetime import date

from django.core.exceptions import ValidationError
from django.test import TestCase
from django.urls import reverse

from apps.cuentas.models import Rol, Usuario
from apps.examenes import pdf
from apps.examenes.models import Examen, OrdenExamenes
from apps.pacientes.models import Paciente


class ExamenesTests(TestCase):
    def setUp(self):
        self.odo = Usuario.objects.create_user("doc", password="x-clave-larga-1", rol=Rol.ODONTOLOGO,
                                               first_name="Carla", last_name="Ruiz", cov="1234", mpps="999")
        self.rec = Usuario.objects.create_user("rec", password="x-clave-larga-1", rol=Rol.RECEPCION)
        self.pac = Paciente.objects.create(nombres="Ana", apellidos="Pérez", fecha_nacimiento=date(1980, 1, 1))
        self.url = reverse("examenes:orden_nueva", args=[self.pac.pk])

    def test_lista_inicial(self):
        self.assertTrue(Examen.objects.filter(nombre="Hematología completa", categoria="hematologia").exists())
        preop = set(Examen.objects.filter(preoperatorio=True).values_list("nombre", flat=True))
        self.assertTrue({"Tiempo de protrombina (PT)", "Tiempo parcial de tromboplastina (PTT)",
                         "Glicemia en ayunas"} <= preop)

    def test_emitir_orden_con_otros_examenes(self):
        self.client.force_login(self.odo)
        self.assertContains(self.client.get(reverse("examenes:ordenes", args=[self.pac.pk])), "Nueva orden")
        pagina = self.client.get(self.url)
        self.assertContains(pagina, "Marcar preoperatorio")
        self.assertContains(pagina, "Coagulación")
        ids = list(Examen.objects.filter(nombre__in=["Hematología completa", "Tiempo de protrombina (PT)"])
                   .values_list("pk", flat=True))
        r = self.client.post(self.url, {"examenes_ids": ids, "otros": "Ferritina, ferritina", "profesional": self.odo.pk,
                                        "motivo": "Preoperatorio de cordales", "indicaciones": "Ayuno de 8 horas."})
        o = OrdenExamenes.objects.get()
        self.assertRedirects(r, reverse("examenes:orden", args=[self.pac.pk, o.pk]))
        self.assertEqual([n for _, n in o.examenes],
                         ["Hematología completa", "Tiempo de protrombina (PT)", "Ferritina"])
        self.assertEqual(o.datos_profesional["cov"], "1234")
        self.assertTrue(Examen.objects.filter(nombre="Ferritina", usos=1).exists())
        self.assertEqual(o.por_categoria()[0], ("Hematología", ["Hematología completa"]))
        self.assertTrue(pdf.generar(o).startswith(b"%PDF"))
        r = self.client.get(reverse("examenes:orden_pdf", args=[self.pac.pk, o.pk]))
        self.assertEqual(r["Content-Type"], "application/pdf")

    def test_sin_examenes_no_se_emite(self):
        self.client.force_login(self.odo)
        r = self.client.post(self.url, {"profesional": self.odo.pk})
        self.assertContains(r, "Marca al menos un examen")
        self.assertFalse(OrdenExamenes.objects.exists())

    def test_inmutable_se_anula_y_se_copia(self):
        o = OrdenExamenes.objects.create(paciente=self.pac, profesional=self.odo, creado_por=self.odo,
                                         examenes=[["quimica", "Glicemia en ayunas"], ["otros", "Algo raro"]])
        o.motivo = "x"
        with self.assertRaises(ValidationError):
            o.save()
        self.client.force_login(self.odo)
        self.client.post(reverse("examenes:orden_anular", args=[self.pac.pk, o.pk]), {"motivo": "Faltó PT"})
        o.refresh_from_db()
        self.assertTrue(o.anulado)
        self.assertTrue(pdf.generar(o).startswith(b"%PDF"))
        r = self.client.get(self.url + f"?copiar={o.pk}")
        self.assertEqual([e.nombre for e in r.context["form"].initial["examenes_ids"]], ["Glicemia en ayunas"])
        self.assertEqual(r.context["form"].initial["otros"], "Algo raro")

    def test_recepcion_no_entra_y_lista_editable(self):
        self.client.force_login(self.rec)
        self.assertEqual(self.client.get(self.url).status_code, 403)
        self.assertEqual(self.client.get(reverse("examenes:lista")).status_code, 403)
        self.client.force_login(self.odo)
        self.client.post(reverse("examenes:examen_nuevo"), {"nombre": "Ferritina", "categoria": "quimica", "orden": 0,
                                                            "activo": "on"})
        self.assertTrue(Examen.objects.filter(nombre="Ferritina", categoria="quimica").exists())

    def test_pdf_largo_cabe(self):
        o = OrdenExamenes.objects.create(paciente=self.pac, profesional=self.odo, creado_por=self.odo,
                                         examenes=[[e.categoria, e.nombre] for e in Examen.objects.all()],
                                         indicaciones="Ayuno de 8 horas.\nTraer resultados a la próxima cita.")
        self.assertTrue(pdf.generar(o).startswith(b"%PDF"))
