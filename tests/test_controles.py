from datetime import date, datetime, timedelta
from decimal import Decimal
from io import StringIO
from pathlib import Path
import tempfile

from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from apps.agenda.models import Cita, EstadoCita
from apps.clinica.models import ItemPlan, PlanTratamiento, Prestacion
from apps.controles import intervalos
from apps.controles.models import ContactoControl, Control, EstadoControl, sumar_meses
from apps.cuentas.models import Rol, Usuario
from apps.pacientes.models import Paciente

HOY = timezone.localdate()


class Base(TestCase):
    def setUp(self):
        self.odo = Usuario.objects.create_user("doc", password="x-clave-larga-1", rol=Rol.ODONTOLOGO,
                                               first_name="Carla", last_name="Ruiz")
        self.rec = Usuario.objects.create_user("rec", password="x-clave-larga-1", rol=Rol.RECEPCION,
                                               first_name="Rosa")
        self.pac = Paciente.objects.create(nombres="Ana", apellidos="Pérez", cedula="V-1", telefono="0414-1234567")
        self.limpieza = Prestacion.objects.create(codigo="L1", nombre="Limpieza", precio=Decimal("35"),
                                                  por_diente=False, control_cantidad=6)
        self.resina = Prestacion.objects.create(codigo="R1", nombre="Resina", precio=Decimal("40"))
        self.endo = Prestacion.objects.create(codigo="E1", nombre="Endodoncia", precio=Decimal("200"), control_cantidad=6)
        self.plan = PlanTratamiento.objects.create(paciente=self.pac, nombre="Plan", profesional=self.odo)

    def control(self, dias=-3, **kw):
        datos = {"paciente": self.pac, "fecha": HOY + timedelta(days=dias), "motivo": "Limpieza", "profesional": self.odo}
        datos.update(kw)
        return Control.objects.create(**datos)

    def cita(self, dias=5, **kw):
        inicio = timezone.make_aware(datetime.combine(HOY + timedelta(days=dias), datetime.min.time().replace(hour=9)))
        return Cita.objects.create(paciente=self.pac, profesional=self.odo, inicio=inicio,
                                   fin=inicio + timedelta(minutes=30), **kw)


class SumarMesesTests(TestCase):
    def test_fin_de_mes(self):
        self.assertEqual(sumar_meses(date(2026, 8, 31), 6), date(2027, 2, 28))
        self.assertEqual(sumar_meses(date(2026, 12, 5), 1), date(2027, 1, 5))
        self.assertEqual(sumar_meses(date(2026, 1, 15), 12), date(2027, 1, 15))


class DesdeEvolucionTests(Base):
    def setUp(self):
        super().setUp()
        self.client.force_login(self.odo)

    def guardar(self, **datos):
        datos = {"fecha": f"{HOY.isoformat()}T10:00", "texto": "Sesión", **datos}
        with self.captureOnCommitCallbacks(execute=True):
            return self.client.post(reverse("clinica:evoluciones", args=[self.pac.pk]), datos, follow=True)

    def test_limpieza_crea_control_a_los_6_meses_y_cierra_el_anterior(self):
        viejo = self.control(prestacion=self.limpieza)
        item = ItemPlan.objects.create(plan=self.plan, prestacion=self.limpieza)
        r = self.guardar(items=[item.pk])
        nuevo = Control.objects.exclude(pk=viejo.pk).get()
        self.assertEqual(nuevo.fecha, sumar_meses(HOY, 6))
        self.assertEqual(nuevo.motivo, "Control de limpieza")
        self.assertEqual(nuevo.profesional, self.odo)
        viejo.refresh_from_db()
        self.assertEqual(viejo.estado, EstadoControl.HECHO)
        self.assertContains(r, "Control en la lista para llamarlo")

    def test_un_control_por_tratamiento_con_los_dientes(self):
        a = ItemPlan.objects.create(plan=self.plan, prestacion=self.endo, diente=36)
        b = ItemPlan.objects.create(plan=self.plan, prestacion=self.endo, diente=11)
        c = ItemPlan.objects.create(plan=self.plan, prestacion=self.resina, diente=16)
        self.guardar(items=[a.pk, b.pk, c.pk])
        self.assertEqual(list(Control.objects.values_list("motivo", flat=True)), ["Control de endodoncia (11, 36)"])

    def test_el_item_del_plan_manda(self):
        # Se agregó al plan con «15 días» aunque la lista dice 6 meses; otro se agregó sin control.
        a = ItemPlan.objects.create(plan=self.plan, prestacion=self.endo, diente=36,
                                    control_cantidad=15, control_unidad="dias")
        b = ItemPlan.objects.create(plan=self.plan, prestacion=self.limpieza, control_cantidad=0)
        self.guardar(items=[a.pk, b.pk])
        c = Control.objects.get()
        self.assertEqual((c.fecha, c.motivo), (HOY + timedelta(days=15), "Control de endodoncia (36)"))

    def test_control_dentro_de_semanas(self):
        self.guardar(**{"control-control_cantidad": "3", "control-control_unidad": "semanas"})
        c = Control.objects.get()
        self.assertEqual((c.fecha, c.motivo), (HOY + timedelta(weeks=3), "Control"))

    def test_control_fijado_por_el_odontologo_y_cumplidos(self):
        pendiente = self.control()
        fecha = (HOY + timedelta(days=90)).isoformat()
        self.guardar(**{"control-fecha": fecha, "control-motivo": "Retiro de puntos", "control-cumplidos": [pendiente.pk]})
        nuevo = Control.objects.get(motivo="Retiro de puntos")
        self.assertEqual(nuevo.fecha.isoformat(), fecha)
        pendiente.refresh_from_db()
        self.assertEqual(pendiente.estado, EstadoControl.HECHO)
        r = self.client.get(reverse("clinica:evoluciones", args=[self.pac.pk]))
        self.assertContains(r, "Retiro de puntos · le toca el")  # se ve en la evolución que lo creó

    def test_sin_fecha_no_crea_nada(self):
        self.guardar()
        self.assertFalse(Control.objects.exists())

    def test_la_pantalla_muestra_el_bloque(self):
        self.control()
        r = self.client.get(reverse("clinica:evoluciones", args=[self.pac.pk]))
        self.assertContains(r, "Dentro de")
        self.assertContains(r, 'data-intervalo="id_control-fecha"')
        self.assertContains(r, "Controles que se hicieron en esta sesión")


class ListaTests(Base):
    def setUp(self):
        super().setUp()
        self.client.force_login(self.rec)
        self.url = reverse("controles:lista")

    def test_recepcion_ve_la_lista_y_el_contador(self):
        self.control(dias=-10, motivo="Limpieza vencida")
        self.control(dias=20, motivo="Pronto")
        self.control(dias=200, motivo="Lejano")
        r = self.client.get(self.url)  # por defecto se ven todos, también los que faltan meses
        self.assertContains(r, "Limpieza vencida")
        self.assertContains(r, "hace 10 días")
        self.assertContains(r, "Pronto")
        self.assertContains(r, "Lejano")
        self.assertLess(r.content.index(b"Limpieza vencida"), r.content.index(b"Lejano"))
        r = self.client.get(self.url, {"periodo": "30"})
        self.assertNotContains(r, "Lejano")
        self.assertContains(r, 'title="Pacientes a quienes ya les toca control">1</span>')
        r = self.client.get(self.url, {"periodo": "vencidos"})
        self.assertNotContains(r, "Pronto")

    def test_filtros(self):
        otro = Usuario.objects.create_user("doc2", password="x-clave-larga-1", rol=Rol.ODONTOLOGO)
        self.control(motivo="De Carla")
        self.control(motivo="De otro", profesional=otro)
        r = self.client.get(self.url, {"profesional": otro.pk})
        self.assertContains(r, "De otro")
        self.assertNotContains(r, "De Carla")
        r = self.client.get(self.url, {"q": "carla"})  # por motivo
        self.assertContains(r, "De Carla")
        c = Control.objects.get(motivo="De Carla")
        ContactoControl.objects.create(control=c, resultado="no_contesta", creado_por=self.rec)
        r = self.client.get(self.url, {"sin_contactar": "1"})
        self.assertNotContains(r, "De Carla")
        self.assertContains(r, "De otro")

    def test_inactivos_no_salen(self):
        self.control(motivo="Inactivo")
        self.pac.activo = False
        self.pac.save()
        self.assertNotContains(self.client.get(self.url), "Inactivo")

    def test_anotar_llamada_y_posponer(self):
        c = self.control()
        manana = HOY + timedelta(days=15)
        r = self.client.post(reverse("controles:contacto", args=[c.pk]), {
            "medio": "llamada", "resultado": "mas_adelante", "nota": "Está de viaje",
            "proximo_contacto": manana.isoformat(), "siguiente": self.url + "?periodo=vencidos"}, follow=True)
        self.assertContains(r, "Vuelve a la lista el")
        c.refresh_from_db()
        self.assertEqual(c.proximo_contacto, manana)
        self.assertEqual(c.contactos.get().creado_por, self.rec)
        self.assertNotContains(r, "Está de viaje")  # pospuesto: ya no sale entre los vencidos
        self.assertEqual(Control.objects.vencidos().count(), 0)

    def test_mas_adelante_pide_fecha(self):
        c = self.control()
        r = self.client.post(reverse("controles:contacto", args=[c.pk]), {"medio": "llamada", "resultado": "mas_adelante"},
                             follow=True)
        self.assertContains(r, "Indica cuándo volver a llamarlo")
        self.assertFalse(c.contactos.exists())

    def test_no_desea_descarta(self):
        c = self.control()
        self.client.post(reverse("controles:contacto", args=[c.pk]), {"medio": "llamada", "resultado": "no_desea"})
        c.refresh_from_db()
        self.assertEqual(c.estado, EstadoControl.DESCARTADO)
        self.assertEqual(c.cerrado_por, self.rec)

    def test_descartar_y_reabrir(self):
        c = self.control()
        self.client.post(reverse("controles:descartar", args=[c.pk]), {"motivo": ""})
        c.refresh_from_db()
        self.assertEqual(c.estado, EstadoControl.PENDIENTE)
        self.client.post(reverse("controles:descartar", args=[c.pk]), {"motivo": "Se mudó"})
        c.refresh_from_db()
        self.assertEqual((c.estado, c.motivo_cierre), (EstadoControl.DESCARTADO, "Se mudó"))
        r = self.client.get(self.url, {"ver": "cerrados"})
        self.assertContains(r, "Se mudó")
        self.client.post(reverse("controles:reabrir", args=[c.pk]))
        c.refresh_from_db()
        self.assertEqual(c.estado, EstadoControl.PENDIENTE)

    def test_nuevo_a_mano_dentro_de_dias(self):
        self.client.post(reverse("controles:nuevo") + f"?paciente={self.pac.pk}",
                         {"motivo": "Retiro de puntos", "fecha": "", "control_cantidad": "10", "control_unidad": "dias"})
        self.assertEqual(Control.objects.get().fecha, HOY + timedelta(days=10))
        r = self.client.post(reverse("controles:nuevo") + f"?paciente={self.pac.pk}", {"motivo": "Sin fecha", "fecha": ""})
        self.assertContains(r, "Indica cuándo le toca")

    def test_nuevo_a_mano_desde_el_paciente(self):
        r = self.client.post(reverse("controles:nuevo") + f"?paciente={self.pac.pk}",
                             {"motivo": "Control de ortodoncia", "fecha": "2027-01-10", "profesional": ""}, follow=True)
        self.assertContains(r, "Control de ortodoncia")  # vuelve a la ficha del paciente
        c = Control.objects.get()
        self.assertEqual((c.paciente, c.creado_por), (self.pac, self.rec))


class AgendarTests(Base):
    def setUp(self):
        super().setUp()
        self.client.force_login(self.rec)

    def test_agendar_desde_el_control(self):
        c = self.control(motivo="Limpieza semestral")
        url = reverse("agenda:nueva") + f"?control={c.pk}&siguiente=/controles/"
        r = self.client.get(url)
        self.assertContains(r, "Cita para el control")
        self.assertContains(r, 'value="Limpieza semestral"')
        fecha = (HOY + timedelta(days=3)).isoformat()
        r = self.client.post(url, {"paciente": self.pac.pk, "profesional": self.odo.pk, "fecha": fecha, "hora": "09:00",
                                   "duracion": 30, "motivo": "Limpieza semestral"})
        self.assertRedirects(r, "/controles/", fetch_redirect_response=False)
        c.refresh_from_db()
        self.assertEqual(c.estado, EstadoControl.AGENDADO)
        self.assertEqual(c.cita, Cita.objects.get())
        self.assertEqual(Control.objects.vencidos().count(), 0)

    def test_la_cita_manda_sobre_el_control(self):
        c = self.control()
        cita = self.cita()
        c.vincular_cita(cita)
        cita.estado = EstadoCita.CANCELADA
        cita.save()
        c.refresh_from_db()
        self.assertEqual(c.estado, EstadoControl.PENDIENTE)
        self.assertTrue(c.cita_caida)
        r = self.client.get(reverse("controles:lista"))
        self.assertContains(r, "se canceló")
        cita.estado = EstadoCita.AGENDADA
        cita.save()
        c.refresh_from_db()
        self.assertEqual(c.estado, EstadoControl.AGENDADO)
        cita.inicio -= timedelta(days=10)
        cita.fin -= timedelta(days=10)
        cita.estado = EstadoCita.ATENDIDA
        cita.save()
        c.refresh_from_db()
        self.assertEqual(c.estado, EstadoControl.HECHO)

    def test_ya_tiene_cita_se_puede_vincular(self):
        c = self.control()
        cita = self.cita(motivo="Revisión")
        r = self.client.get(reverse("controles:lista"))
        self.assertContains(r, "Ya tiene cita el")
        self.client.post(reverse("controles:vincular", args=[c.pk]), {"cita": cita.pk})
        c.refresh_from_db()
        self.assertEqual((c.estado, c.cita), (EstadoControl.AGENDADO, cita))


class PrestacionesTests(TestCase):
    def test_csv_con_control(self):
        call_command("cargar_prestaciones", stdout=StringIO())
        self.assertEqual(Prestacion.objects.get(codigo="PREV-01").control_texto, "6 meses")
        self.assertEqual(Prestacion.objects.get(codigo="PROT-05").control_texto, "1 año")
        self.assertIsNone(Prestacion.objects.get(codigo="DIAG-01").control_cantidad)
        with tempfile.TemporaryDirectory() as d:
            ruta = Path(d) / "p.csv"
            ruta.write_text("codigo,nombre,precio\nPREV-01,Limpieza,40\n", encoding="utf-8")
            call_command("cargar_prestaciones", str(ruta), stdout=StringIO())
        self.assertEqual(Prestacion.objects.get(codigo="PREV-01").control_cantidad, 6)  # sin la columna no se toca
        with tempfile.TemporaryDirectory() as d:
            ruta = Path(d) / "p.csv"
            ruta.write_text("codigo,nombre,precio,control\nPREV-01,Limpieza,40,15 días\nX-1,Otro,5,2 semanas\n",
                            encoding="utf-8")
            call_command("cargar_prestaciones", str(ruta), stdout=StringIO())
        self.assertEqual(Prestacion.objects.get(codigo="PREV-01").control_texto, "15 días")
        self.assertEqual(Prestacion.objects.get(codigo="X-1").control_texto, "2 semanas")

    def test_leer_y_texto(self):
        self.assertEqual(intervalos.leer("6"), (6, "meses"))
        self.assertEqual(intervalos.leer("1 Año"), (1, "anios"))
        self.assertEqual(intervalos.leer("3 sem"), (3, "semanas"))
        with self.assertRaises(ValueError):
            intervalos.leer("pronto")
        self.assertEqual(intervalos.texto(1, "semanas"), "1 semana")
        self.assertEqual(intervalos.texto(10, "dias"), "10 días")
        self.assertEqual(intervalos.sumar(date(2026, 12, 5), 2, "semanas"), date(2026, 12, 19))
        self.assertEqual(intervalos.sumar(date(2026, 12, 5), 1, "anios"), date(2027, 12, 5))


class PlanTests(Base):
    def setUp(self):
        super().setUp()
        self.client.force_login(self.odo)
        self.url = reverse("clinica:plan", args=[self.pac.pk, self.plan.pk])

    def test_agregar_con_control_propio_o_sin_control(self):
        r = self.client.get(self.url)
        self.assertContains(r, "Control a los")
        self.assertContains(r, '"%d": [6, "meses"]' % self.limpieza.pk)
        self.client.post(self.url, {"prestacion": self.limpieza.pk, "fase": 1, "cantidad": 1, "descuento": 0,
                                    "control_cantidad": 4, "control_unidad": "meses"})
        self.client.post(self.url, {"prestacion": self.limpieza.pk, "fase": 1, "cantidad": 1, "descuento": 0,
                                    "control_cantidad": "", "control_unidad": "meses"})
        con, sin = ItemPlan.objects.order_by("id")
        self.assertEqual(con.control, (4, "meses"))
        self.assertIsNone(sin.control)
        self.assertEqual(sin.control_cantidad, 0)

    def test_cambiar_control_de_un_item_pendiente(self):
        item = ItemPlan.objects.create(plan=self.plan, prestacion=self.resina, diente=16)
        self.assertIsNone(item.control)
        url = reverse("clinica:item_control", args=[self.pac.pk, self.plan.pk, item.pk])
        self.client.post(url, {"control_cantidad": "2", "control_unidad": "semanas"})
        item.refresh_from_db()
        self.assertEqual(item.control_texto, "2 semanas")
        self.client.post(url, {"control_cantidad": "", "control_unidad": "meses"})
        item.refresh_from_db()
        self.assertIsNone(item.control)
        r = self.client.post(url, {"control_cantidad": "5", "control_unidad": "siglos"}, follow=True)
        self.assertContains(r, "Indica cada cuánto")

    def test_precios_con_unidad(self):
        self.odo.is_superuser = True
        self.odo.save()
        r = self.client.post(reverse("clinica:prestacion_editar", args=[self.resina.pk]), {
            "nombre": "Resina", "categoria": "", "codigo": "R1", "precio": "40", "por_diente": "on",
            "hallazgo_odontograma": "", "control_cantidad": "1", "control_unidad": "anios", "activo": "on"})
        self.assertEqual(r.status_code, 302)
        self.resina.refresh_from_db()
        self.assertEqual(self.resina.control_texto, "1 año")
