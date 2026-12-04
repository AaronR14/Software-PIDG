import gzip
import json
import tempfile
from datetime import datetime, timedelta
from pathlib import Path

from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse

from apps.cuentas.models import Rol, Usuario
from apps.cuentas.respaldo import ErrorRespaldo, hay_respaldo_de_hoy, respaldar
from apps.pacientes.models import Paciente


class RespaldoTests(TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.d = Path(self.tmp.name)
        self.media = self.d / "media"
        (self.media / "pacientes/1").mkdir(parents=True)
        (self.media / "pacientes/1/rx.png").write_bytes(b"rx")
        Paciente.objects.create(nombres="Ana", apellidos="Pérez", cedula="V-1")

    def tearDown(self):
        self.tmp.cleanup()

    def test_respaldo_se_restaura(self):
        r = respaldar(self.media, self.d / "resp")
        Paciente.objects.all().delete()
        call_command("loaddata", str(r["archivo"]), verbosity=0)
        self.assertEqual(Paciente.objects.get().cedula, "V-1")

    def test_rotacion_y_archivos(self):
        inicio = datetime(2026, 1, 1, 13, 0)
        for i in range(33):
            r = respaldar(self.media, self.d / "resp", conservar=30, ahora=inicio + timedelta(days=i))
        self.assertEqual(len(list((self.d / "resp/base").glob("*.json.gz"))), 30)
        self.assertTrue((self.d / "resp/archivos/pacientes/1/rx.png").exists())
        self.assertEqual(r["archivos_copiados"], 0)
        self.assertTrue(hay_respaldo_de_hoy(self.d / "resp", inicio + timedelta(days=32)))

    def test_copia_extra(self):
        extra = self.d / "drive"
        extra.mkdir()
        r = respaldar(self.media, self.d / "resp", extra=str(extra))
        self.assertTrue(r["copia_extra"].exists())
        self.assertTrue((extra / "archivos/pacientes/1/rx.png").exists())

    def test_copia_extra_desconectada_avisa(self):
        with self.assertRaises(ErrorRespaldo):
            respaldar(self.media, self.d / "resp", extra=str(self.d / "no-existe"))


class DescargaRespaldoTests(TestCase):
    def setUp(self):
        self.admin = Usuario.objects.create_user("aaron", password="x-clave-larga-1", rol=Rol.ODONTOLOGO, is_superuser=True, is_staff=True)
        self.odo = Usuario.objects.create_user("doc", password="x-clave-larga-1", rol=Rol.ODONTOLOGO)
        Paciente.objects.create(nombres="Ana", apellidos="Pérez")

    def test_solo_administrador_descarga(self):
        self.client.force_login(self.odo)
        self.assertEqual(self.client.post(reverse("descargar_respaldo")).status_code, 403)
        self.client.force_login(self.admin)
        r = self.client.post(reverse("descargar_respaldo"))
        self.assertEqual(r.status_code, 200)
        datos = json.loads(gzip.decompress(r.content))
        self.assertIn("pacientes.paciente", {x["model"] for x in datos})

    def test_get_no_descarga(self):
        self.client.force_login(self.admin)
        self.assertEqual(self.client.get(reverse("descargar_respaldo")).status_code, 405)


class AppInstalableTests(TestCase):
    def test_manifest(self):
        r = self.client.get(reverse("manifest"))
        datos = json.loads(r.content)
        self.assertEqual(datos["display"], "standalone")
        self.assertEqual(len(datos["icons"]), 2)
