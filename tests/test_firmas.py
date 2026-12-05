import base64
from datetime import timedelta
from unittest import mock
from decimal import Decimal
from io import BytesIO

from django.core.exceptions import ValidationError
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from PIL import Image, ImageDraw

from apps.clinica import presupuesto
from apps.clinica.models import EstadoPlan, Evolucion, ItemPlan, PlanTratamiento, Prestacion
from apps.cuentas.models import Rol, Usuario
from apps.firmas import pdf
from apps.firmas.models import Consentimiento, Firma, PlantillaConsentimiento, SolicitudFirma
from apps.pacientes.models import Paciente


def trazo(vacio=False):
    img = Image.new("RGBA", (600, 200), (0, 0, 0, 0))
    if not vacio:
        ImageDraw.Draw(img).line([(40, 150), (200, 60), (380, 140), (560, 50)], fill=(20, 30, 40, 255), width=4)
    b = BytesIO()
    img.save(b, format="PNG")
    return "data:image/png;base64," + base64.b64encode(b.getvalue()).decode()


class Base(TestCase):
    def setUp(self):
        self.odo = Usuario.objects.create_user("doc", password="x-clave-larga-1", rol=Rol.ODONTOLOGO,
                                               first_name="Aaron", last_name="Palacios")
        self.rec = Usuario.objects.create_user("rec", password="x-clave-larga-1", rol=Rol.RECEPCION)
        self.pac = Paciente.objects.create(nombres="Ana", apellidos="Pérez", cedula="V-1")
        self.resina = Prestacion.objects.create(codigo="R1", nombre="Resina", precio=Decimal("40"))
        self.plan = PlanTratamiento.objects.create(paciente=self.pac, nombre="Plan inicial", profesional=self.odo,
                                                   estado=EstadoPlan.PRESENTADO)
        ItemPlan.objects.create(plan=self.plan, prestacion=self.resina, diente=16)
        self.client.force_login(self.odo)

    def firmar_url(self, tipo, obj):
        return reverse("firmas:firmar", args=[self.pac.pk, tipo, obj.pk])

    def datos(self, **kw):
        return {"firmante": "Ana Pérez", "calidad": "paciente", "cedula_firmante": "V-1", "trazo": trazo(), **kw}


class PlantillaTests(Base):
    def test_hay_plantilla_generica_y_se_rellena(self):
        p = PlantillaConsentimiento.objects.get(nombre="Tratamiento odontológico general")
        texto = p.rellenar(self.pac, self.odo, "diente 36")
        self.assertIn("Ana Pérez", texto)
        self.assertIn("V-1", texto)
        self.assertIn("diente 36", texto)
        self.assertNotIn("{paciente}", texto)

    def test_marcador_desconocido_no_rompe(self):
        p = PlantillaConsentimiento(nombre="X", texto="Hola {paciente} {otro}")
        self.assertEqual(p.rellenar(self.pac, self.odo), "Hola Ana Pérez {otro}")

    def test_recepcion_no_edita_plantillas(self):
        self.client.force_login(self.rec)
        self.assertEqual(self.client.get(reverse("firmas:plantillas")).status_code, 403)

    def test_editar_plantilla_no_cambia_consentimientos_generados(self):
        p = PlantillaConsentimiento.objects.create(nombre="Endodoncia", texto="Endo para {paciente}")
        r = self.client.post(reverse("firmas:consentimientos", args=[self.pac.pk]),
                             {"plantilla": p.pk, "detalle": "36", "profesional": self.odo.pk})
        c = Consentimiento.objects.get()
        self.assertRedirects(r, reverse("firmas:consentimiento", args=[self.pac.pk, c.pk]))
        self.client.post(reverse("firmas:plantilla_editar", args=[p.pk]),
                         {"nombre": "Endodoncia", "texto": "Otro texto", "activo": "on"})
        c.refresh_from_db()
        self.assertEqual(c.texto, "Endo para Ana Pérez")


class FirmaPantallaTests(Base):
    def setUp(self):
        super().setUp()
        self.c = Consentimiento.objects.create(paciente=self.pac, titulo="Exodoncia", texto="Texto", profesional=self.odo)

    def test_firmar_consentimiento_en_pantalla(self):
        r = self.client.post(self.firmar_url("consentimiento", self.c), self.datos())
        self.assertRedirects(r, reverse("firmas:consentimiento", args=[self.pac.pk, self.c.pk]))
        f = Firma.objects.get()
        self.assertEqual(f.medio, "pantalla")
        self.assertEqual(f.recogida_por, self.odo)
        self.assertEqual(len(f.hash_documento), 64)
        self.assertIn("Texto", f.documento)
        self.assertTrue(f.documento_vigente())
        self.assertTrue(bytes(f.imagen).startswith(b"\x89PNG"))
        self.assertEqual(self.client.get(reverse("firmas:firma_imagen", args=[f.pk]))["Content-Type"], "image/png")

    def test_firma_en_blanco_se_rechaza(self):
        r = self.client.post(self.firmar_url("consentimiento", self.c), self.datos(trazo=trazo(vacio=True)))
        self.assertContains(r, "en blanco")
        self.assertFalse(Firma.objects.exists())

    def test_representante_debe_dar_cedula(self):
        r = self.client.post(self.firmar_url("consentimiento", self.c),
                             self.datos(calidad="representante", cedula_firmante=""))
        self.assertContains(r, "cédula del representante")

    def test_firma_es_inmutable_y_no_se_borra(self):
        self.client.post(self.firmar_url("consentimiento", self.c), self.datos())
        f = Firma.objects.get()
        f.firmante = "Otra persona"
        with self.assertRaises(ValidationError):
            f.save()
        with self.assertRaises(ValidationError):
            f.delete()
        f = Firma.objects.get()
        f.anular(self.odo, "Firmó la persona equivocada")
        self.assertTrue(Firma.objects.get().anulado)

    def test_firmar_plan_lo_acepta_y_sale_en_el_pdf(self):
        self.client.post(self.firmar_url("plan", self.plan), self.datos())
        self.plan.refresh_from_db()
        self.assertEqual(self.plan.estado, EstadoPlan.ACEPTADO)
        f = Firma.objects.get(tipo="plan")
        self.assertIn("Resina, diente 16: 40,00 USD", f.documento)
        contenido = presupuesto.generar(self.plan, comprimir=False)
        self.assertIn(b"Huella del documento", contenido)

    def test_si_el_plan_cambia_la_firma_lo_indica(self):
        self.client.post(self.firmar_url("plan", self.plan), self.datos())
        ItemPlan.objects.create(plan=self.plan, prestacion=self.resina, diente=26)
        f = Firma.objects.get()
        self.assertFalse(f.documento_vigente())
        self.assertNotIn(b"Huella del documento", presupuesto.generar(self.plan, comprimir=False))
        r = self.client.get(reverse("clinica:plan", args=[self.pac.pk, self.plan.pk]))
        self.assertContains(r, "cambió después de la firma")

    def test_firmar_evolucion_y_pdf(self):
        e = Evolucion.objects.create(paciente=self.pac, profesional=self.odo, texto="Resina en 16")
        self.client.post(self.firmar_url("evolucion", e), self.datos())
        self.assertTrue(e.firmas.exists())
        r = self.client.get(reverse("firmas:pdf", args=[self.pac.pk, "evolucion", e.pk]))
        self.assertEqual(r["Content-Type"], "application/pdf")
        self.assertTrue(pdf.generar("evolucion", e, e.firmas.first()).startswith(b"%PDF"))

    def test_recepcion_firma_presupuesto_pero_no_lo_clinico(self):
        self.client.force_login(self.rec)
        self.assertEqual(self.client.get(self.firmar_url("plan", self.plan)).status_code, 200)
        r = self.client.post(self.firmar_url("plan", self.plan), self.datos())
        self.assertRedirects(r, reverse("pacientes:detalle", args=[self.pac.pk]))
        self.assertEqual(self.client.get(self.firmar_url("consentimiento", self.c)).status_code, 403)
        self.assertEqual(self.client.get(reverse("firmas:consentimientos", args=[self.pac.pk])).status_code, 403)

    def test_menor_firma_representante(self):
        self.pac.fecha_nacimiento = timezone.localdate() - timedelta(days=365 * 8)
        self.pac.save()
        r = self.client.get(self.firmar_url("consentimiento", self.c))
        self.assertContains(r, "firma su representante legal")


class FirmaTelefonoTests(Base):
    def setUp(self):
        super().setUp()
        self.c = Consentimiento.objects.create(paciente=self.pac, titulo="Exodoncia", texto="Texto", profesional=self.odo)

    def pedir(self):
        r = self.client.post(reverse("firmas:solicitar", args=[self.pac.pk, "consentimiento", self.c.pk]),
                             {"firmante": "Ana Pérez", "calidad": "paciente", "cedula_firmante": "V-1"})
        s = SolicitudFirma.objects.latest("id")
        self.assertRedirects(r, f"{self.firmar_url('consentimiento', self.c)}?solicitud={s.pk}#telefono",
                             fetch_redirect_response=False)
        return s

    def test_flujo_completo_con_qr(self):
        s = self.pedir()
        r = self.client.get(f"{self.firmar_url('consentimiento', self.c)}?solicitud={s.pk}", HTTP_HOST="127.0.0.1:8000")
        self.assertContains(r, "<svg")
        self.assertContains(r, "viewBox=")  # sin viewBox el CSS recorta el QR
        self.assertContains(r, "no podrá abrir")  # corre en 127.0.0.1 en las pruebas
        estado = reverse("firmas:solicitud_estado", args=[s.pk])
        self.assertEqual(self.client.get(estado).json()["estado"], "pendiente")

        telefono = self.client_class()  # el teléfono no tiene sesión
        url = reverse("firmas:telefono", args=[s.token])
        self.assertContains(telefono.get(url), "Exodoncia")
        r = telefono.post(url, {"trazo": trazo()})
        self.assertContains(r, "quedó registrada")
        f = Firma.objects.get()
        self.assertEqual((f.medio, f.recogida_por, f.firmante), ("telefono", self.odo, "Ana Pérez"))

        datos = self.client.get(estado).json()
        self.assertEqual(datos["estado"], "firmada")
        self.assertEqual(datos["url"], reverse("firmas:consentimiento", args=[self.pac.pk, self.c.pk]))
        # Un solo uso.
        telefono.post(url, {"trazo": trazo()})
        self.assertEqual(Firma.objects.count(), 1)

    def test_enlace_vencido_o_cancelado(self):
        s = self.pedir()
        s.expira_en = timezone.now() - timedelta(seconds=1)
        s.save()
        telefono = self.client_class()
        url = reverse("firmas:telefono", args=[s.token])
        self.assertEqual(telefono.get(url).status_code, 410)
        self.assertEqual(telefono.post(url, {"trazo": trazo()}).status_code, 410)
        s2 = self.pedir()
        self.client.post(reverse("firmas:solicitud_cancelar", args=[s2.pk]))
        self.assertEqual(telefono.get(reverse("firmas:telefono", args=[s2.token])).status_code, 410)
        self.assertEqual(telefono.get(reverse("firmas:telefono", args=["no-existe"])).status_code, 404)
        self.assertFalse(Firma.objects.exists())

    def test_nuevo_codigo_cancela_el_anterior(self):
        s1 = self.pedir()
        self.pedir()
        s1.refresh_from_db()
        self.assertTrue(s1.cancelada)

    def test_con_url_configurada_no_avisa(self):
        s = self.pedir()
        with self.settings(CONSULTORIO_URL_FIRMAS="https://pidg.onrender.com"):
            r = self.client.get(f"{self.firmar_url('consentimiento', self.c)}?solicitud={s.pk}")
        self.assertNotContains(r, "no podrá abrir")
        self.assertContains(r, f"https://pidg.onrender.com/firmas/f/{s.token}/")

    def test_si_el_programa_escucha_en_la_red_el_qr_usa_la_ip_de_la_pc(self):
        s = self.pedir()
        with mock.patch("apps.firmas.views._ip_local", return_value="192.168.1.20"), \
             mock.patch("apps.firmas.views._escucha_en", return_value=True):
            r = self.client.get(f"{self.firmar_url('consentimiento', self.c)}?solicitud={s.pk}", HTTP_HOST="127.0.0.1:8000")
        self.assertNotContains(r, "no podrá abrir")
        self.assertContains(r, f"http://192.168.1.20:8000/firmas/f/{s.token}/")

    def test_abierto_solo_para_la_pc_avisa(self):
        s = self.pedir()
        with mock.patch("apps.firmas.views._escucha_en", return_value=False):
            r = self.client.get(f"{self.firmar_url('consentimiento', self.c)}?solicitud={s.pk}", HTTP_HOST="127.0.0.1:8000")
        self.assertContains(r, "runserver 0.0.0.0:8000")
