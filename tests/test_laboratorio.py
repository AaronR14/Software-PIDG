"""Órdenes de laboratorio: como un récipe (se emite, se imprime y listo). Sin costo ni seguimiento."""

from datetime import date, time, timedelta
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from apps.clinica.models import ItemPlan, PlanTratamiento, Prestacion
from apps.cuentas.models import Rol, Usuario
from apps.laboratorio import pdf
from apps.laboratorio.models import Laboratorio, OrdenLaboratorio, normalizar_dientes
from apps.pacientes.models import Paciente

D = Decimal


class Base(TestCase):
    def setUp(self):
        self.odo = Usuario.objects.create_user("doc", password="x-clave-larga-1", rol=Rol.ODONTOLOGO,
                                               first_name="Carla", last_name="Ruiz", cov="1234")
        self.rec = Usuario.objects.create_user("rec", password="x-clave-larga-1", rol=Rol.RECEPCION)
        self.pac = Paciente.objects.create(nombres="Ana", apellidos="Pérez", cedula="V-1", sexo="F",
                                           fecha_nacimiento=date(1980, 1, 1))
        self.lab = Laboratorio.objects.create(nombre="Lab Dental Caracas", telefono="0212-555", dias_habituales=7)
        self.corona = Prestacion.objects.create(nombre="Corona de zirconio", precio=D("300"))
        self.plan = PlanTratamiento.objects.create(paciente=self.pac, profesional=self.odo)
        self.item = ItemPlan.objects.create(plan=self.plan, prestacion=self.corona, diente=16)
        self.hoy = timezone.localdate()

    def datos(self, **kw):
        d = {"laboratorio": self.lab.pk, "odontologo": self.odo.pk, "item_plan": "", "trabajo": "Corona de zirconio",
             "dientes": "16", "material": "Zirconio", "color": "A2", "adjuntos": ["impresion", "mordida"],
             "instrucciones": "Contacto proximal firme.\nMargen en hombro.", "fecha_orden": self.hoy.isoformat(),
             "entrega_fecha": (self.hoy + timedelta(days=7)).isoformat(), "entrega_hora": "14:30"}
        d.update(kw)
        return d

    def orden(self, **kw):
        campos = {"paciente": self.pac, "odontologo": self.odo, "laboratorio": self.lab, "trabajo": "Corona",
                  "dientes": "16", "creado_por": self.odo}
        campos.update(kw)
        return OrdenLaboratorio.objects.create(**campos)


class OrdenTests(Base):
    def test_odontologo_emite_orden_desde_la_ficha(self):
        self.client.force_login(self.odo)
        pagina = self.client.get(reverse("laboratorio:ordenes_paciente", args=[self.pac.pk])).content.decode()
        self.assertIn("Nueva orden", pagina)
        r = self.client.post(reverse("laboratorio:orden_nueva", args=[self.pac.pk]), self.datos(dientes="21 11, 11"))
        o = OrdenLaboratorio.objects.get()
        self.assertRedirects(r, reverse("laboratorio:orden", args=[self.pac.pk, o.pk]))
        self.assertEqual((o.dientes, o.creado_por, o.adjuntos), ("21, 11", self.odo, ["impresion", "mordida"]))
        self.assertEqual(o.entrega_hora, time(14, 30))
        pagina = self.client.get(reverse("laboratorio:orden", args=[self.pac.pk, o.pk])).content.decode()
        self.assertIn("2:30 p. m.", pagina)
        self.assertIn("Imprimir orden", pagina)

    def test_desde_tratamiento_del_plan_precarga_datos(self):
        self.client.force_login(self.odo)
        r = self.client.get(reverse("laboratorio:orden_nueva", args=[self.pac.pk]) + f"?item={self.item.pk}")
        self.assertEqual(r.context["form"].initial["trabajo"], "Corona de zirconio")
        self.assertEqual(r.context["form"].initial["dientes"], "16")
        self.client.post(reverse("laboratorio:orden_nueva", args=[self.pac.pk]), self.datos(item_plan=self.item.pk))
        o = OrdenLaboratorio.objects.get()
        self.assertEqual(o.item_plan, self.item)
        plan = self.client.get(reverse("clinica:plan", args=[self.pac.pk, self.plan.pk])).content.decode()
        self.assertIn(f"Orden {o.numero}", plan)

    def test_dientes_invalidos(self):
        with self.assertRaises(ValidationError):
            normalizar_dientes("19")
        self.assertEqual(normalizar_dientes("55-54"), "55, 54")
        self.client.force_login(self.odo)
        r = self.client.post(reverse("laboratorio:orden_nueva", args=[self.pac.pk]), self.datos(dientes="99"))
        self.assertEqual(r.status_code, 200)
        self.assertFalse(OrdenLaboratorio.objects.exists())

    def test_como_un_recipe_no_se_edita_se_anula_y_se_copia(self):
        o = self.orden(color="A2")
        o.color = "A3"
        with self.assertRaises(ValidationError):
            o.save()
        self.client.force_login(self.odo)
        self.client.post(reverse("laboratorio:orden_anular", args=[self.pac.pk, o.pk]), {"motivo": "Color errado"})
        o.refresh_from_db()
        self.assertTrue(o.anulado)
        r = self.client.get(reverse("laboratorio:orden_nueva", args=[self.pac.pk]) + f"?copiar={o.pk}")
        self.assertEqual(r.context["form"].initial["color"], "A2")

    def test_sin_costo_sin_estados_y_sin_zona_en_el_menu(self):
        campos = {f.name for f in OrdenLaboratorio._meta.get_fields()}
        self.assertFalse(campos & {"costo", "pagada_laboratorio", "restar_en_liquidacion", "estado"})
        self.client.force_login(self.odo)
        r = self.client.get(reverse("laboratorio:orden", args=[self.pac.pk, self.orden().pk]))
        self.assertNotContains(r, "Costo")
        self.assertNotContains(self.client.get(reverse("agenda:dia")), "/laboratorio/")

    def test_recepcion_no_entra(self):
        o = self.orden()
        self.client.force_login(self.rec)
        for url in (reverse("laboratorio:orden_nueva", args=[self.pac.pk]),
                    reverse("laboratorio:ordenes_paciente", args=[self.pac.pk]),
                    reverse("laboratorio:orden_pdf", args=[self.pac.pk, o.pk])):
            self.assertEqual(self.client.get(url).status_code, 403)

    def test_orden_de_otro_paciente_da_404(self):
        otro = Paciente.objects.create(nombres="Luis", apellidos="Gómez")
        o = self.orden()
        self.client.force_login(self.odo)
        self.assertEqual(self.client.get(reverse("laboratorio:orden", args=[otro.pk, o.pk])).status_code, 404)


class PdfTests(Base):
    def test_pdf_con_todo_y_anulada(self):
        o = self.orden(color="A2", material="Zirconio", dientes="16, 26, 55", adjuntos=["impresion"],
                       instrucciones="Línea\n" * 80, entrega_fecha=self.hoy, entrega_hora=time(15, 0))
        self.assertTrue(pdf.generar(o).startswith(b"%PDF"))
        o.anular(self.odo, "Prueba")
        self.assertTrue(pdf.generar(o).startswith(b"%PDF"))
        self.assertIn("orden-laboratorio-", pdf.nombre_archivo(o))
