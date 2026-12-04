from datetime import date, timedelta
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from apps.caja.models import Pago
from apps.clinica.models import EstadoItem, ItemPlan, PlanTratamiento, Prestacion, RegistroOdontograma
from apps.cuentas.models import Rol, Usuario
from apps.pacientes.models import Paciente


class Base(TestCase):
    def setUp(self):
        self.odo = Usuario.objects.create_user("doc", password="x-clave-larga-1", rol=Rol.ODONTOLOGO)
        self.rec = Usuario.objects.create_user("rec", password="x-clave-larga-1", rol=Rol.RECEPCION)
        self.pac = Paciente.objects.create(nombres="Ana", apellidos="Pérez", cedula="V-1")


class LoginYRolesTests(Base):
    def test_sin_sesion_redirige_al_login(self):
        r = self.client.get(reverse("agenda:semana"))
        self.assertRedirects(r, f"{reverse('login')}?next={reverse('agenda:semana')}")

    def test_login_funciona(self):
        r = self.client.post(reverse("login"), {"username": "rec", "password": "x-clave-larga-1"})
        self.assertRedirects(r, reverse("inicio"))

    def test_recepcion_ve_agenda_pacientes_y_caja(self):
        self.client.force_login(self.rec)
        for url in (reverse("agenda:semana"), reverse("pacientes:lista"), reverse("caja:dia"),
                    reverse("pacientes:detalle", args=[self.pac.pk])):
            self.assertEqual(self.client.get(url).status_code, 200, url)

    def test_recepcion_no_ve_ficha_clinica(self):
        self.client.force_login(self.rec)
        r = self.client.get(reverse("clinica:ficha", args=[self.pac.pk]))
        self.assertEqual(r.status_code, 403)
        detalle = self.client.get(reverse("pacientes:detalle", args=[self.pac.pk]))
        self.assertNotContains(detalle, "Ficha clínica")

    def test_odontologo_ve_ficha_clinica(self):
        self.client.force_login(self.odo)
        self.assertEqual(self.client.get(reverse("clinica:ficha", args=[self.pac.pk])).status_code, 200)


class AnulacionTests(Base):
    def test_pago_no_se_borra_y_se_anula_con_motivo(self):
        pago = Pago.objects.create(paciente=self.pac, monto=Decimal("20"), creado_por=self.rec)
        with self.assertRaises(ValidationError):
            pago.delete()
        with self.assertRaises(ValidationError):
            Pago.objects.all().delete()
        with self.assertRaises(ValidationError):
            pago.anular(self.rec, "  ")
        pago.anular(self.rec, "Monto mal digitado")
        pago.refresh_from_db()
        self.assertTrue(pago.anulado)
        self.assertEqual(pago.anulado_por, self.rec)
        self.assertIsNotNone(pago.anulado_en)
        self.assertEqual(Pago.objects.vigentes().count(), 0)


class SaldoTests(Base):
    def test_saldo_es_realizado_menos_pagado(self):
        limpieza = Prestacion.objects.create(nombre="Limpieza", precio=Decimal("30"), por_diente=False)
        resina = Prestacion.objects.create(nombre="Resina", precio=Decimal("40"))
        plan = PlanTratamiento.objects.create(paciente=self.pac)
        ItemPlan.objects.create(plan=plan, prestacion=limpieza, estado=EstadoItem.REALIZADO)
        ItemPlan.objects.create(plan=plan, prestacion=resina, diente=16, caras="O")  # pendiente
        self.assertEqual(plan.subtotal, Decimal("70"))
        Pago.objects.create(paciente=self.pac, plan=plan, monto=Decimal("10"))
        self.assertEqual(self.pac.saldo(), Decimal("20"))


class OdontogramaTests(Base):
    def test_diente_fdi_invalido(self):
        r = RegistroOdontograma(paciente=self.pac, diente=19, hallazgo="Caries")
        with self.assertRaises(ValidationError):
            r.full_clean()

    def test_caras_se_normalizan(self):
        r = RegistroOdontograma(paciente=self.pac, diente=36, caras="dom", hallazgo="Caries")
        r.full_clean()
        self.assertEqual(r.caras, "MOD")

    def test_versiones_por_dia(self):
        ayer = timezone.now() - timedelta(days=1)
        r = RegistroOdontograma.objects.create(paciente=self.pac, diente=11, hallazgo="Caries", creado_en=ayer)
        r.anular(self.odo, "Era una mancha, no caries")
        RegistroOdontograma.objects.create(paciente=self.pac, diente=11, hallazgo="Mancha")
        qs = RegistroOdontograma.objects.filter(paciente=self.pac)
        hoy = timezone.localdate()
        self.assertEqual([x.hallazgo for x in qs.version_al(hoy - timedelta(days=1))], ["Caries"])
        self.assertEqual([x.hallazgo for x in qs.version_al(hoy)], ["Mancha"])
        self.assertEqual(qs.versiones(), [hoy, hoy - timedelta(days=1)])

    def test_denticion_mixta_en_menores_de_13(self):
        self.pac.fecha_nacimiento = date.today().replace(year=date.today().year - 8)
        self.assertEqual(self.pac.denticion_efectiva, "mixta")


class PrimerUsoTests(TestCase):
    def test_sin_usuarios_lleva_a_primer_uso_y_crea_odontologo(self):
        r = self.client.get(reverse("login"))
        self.assertRedirects(r, reverse("primer_uso"))
        r = self.client.post(reverse("primer_uso"), {
            "username": "aaron", "first_name": "Aaron", "last_name": "",
            "password1": "una-clave-bien-larga-9", "password2": "una-clave-bien-larga-9",
        })
        self.assertRedirects(r, reverse("inicio"))
        u = Usuario.objects.get()
        self.assertEqual(u.rol, Rol.ODONTOLOGO)
        self.assertTrue(u.is_superuser)

    def test_primer_uso_se_cierra_cuando_hay_usuarios(self):
        Usuario.objects.create_user("x", password="x-clave-larga-1")
        self.assertRedirects(self.client.get(reverse("primer_uso")), reverse("login"))


class RespaldoTests(TestCase):
    def test_respaldo_diario_y_rotacion(self):
        import sqlite3
        import tempfile
        from pathlib import Path

        from apps.cuentas.respaldo import respaldar

        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            base = d / "base.sqlite3"
            con = sqlite3.connect(base)
            con.execute("create table t (x)")
            con.execute("insert into t values (1)")
            con.commit()
            con.close()
            for i in range(35):
                respaldar(base, d / "resp", hoy=date(2026, 1, 1) + timedelta(days=i))
            archivos = sorted((d / "resp").glob("*.sqlite3"))
            self.assertEqual(len(archivos), 30)
            self.assertEqual(archivos[-1].name, "consultorio-2026-02-04.sqlite3")
            self.assertEqual(sqlite3.connect(archivos[-1]).execute("select x from t").fetchone(), (1,))
