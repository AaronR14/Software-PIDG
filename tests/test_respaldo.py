import sqlite3
import tempfile
from datetime import datetime, timedelta
from pathlib import Path

from django.test import SimpleTestCase

from apps.cuentas.respaldo import ErrorRespaldo, hay_respaldo_de_hoy, respaldar
from servidor import leer_config


class RespaldoTests(SimpleTestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.d = Path(self.tmp.name)
        self.base = self.d / "base.sqlite3"
        con = sqlite3.connect(self.base)
        con.execute("create table t (x)")
        con.execute("insert into t values (1)")
        con.commit()
        con.close()
        self.db = {"ENGINE": "django.db.backends.sqlite3", "NAME": self.base}
        self.media = self.d / "media"
        (self.media / "pacientes/1").mkdir(parents=True)
        (self.media / "pacientes/1/rx.png").write_bytes(b"rx")

    def tearDown(self):
        self.tmp.cleanup()

    def test_respaldo_sqlite_con_archivos_y_rotacion(self):
        inicio = datetime(2026, 1, 1, 13, 0)
        for i in range(35):
            r = respaldar(self.db, self.media, self.d / "resp", conservar=30, ahora=inicio + timedelta(days=i))
        copias = sorted((self.d / "resp/base").glob("*.sqlite3"))
        self.assertEqual(len(copias), 30)
        self.assertEqual(sqlite3.connect(r["archivo"]).execute("select x from t").fetchone(), (1,))
        self.assertTrue((self.d / "resp/archivos/pacientes/1/rx.png").exists())
        self.assertEqual(r["archivos_copiados"], 0)  # ya estaba copiado del primer día
        self.assertTrue(hay_respaldo_de_hoy(self.d / "resp", inicio + timedelta(days=34)))
        self.assertFalse(hay_respaldo_de_hoy(self.d / "resp", inicio + timedelta(days=40)))

    def test_copia_extra(self):
        extra = self.d / "pendrive"
        extra.mkdir()
        r = respaldar(self.db, self.media, self.d / "resp", extra=str(extra))
        self.assertTrue(r["copia_extra"].exists())
        self.assertTrue((extra / "archivos/pacientes/1/rx.png").exists())

    def test_copia_extra_desconectada_avisa(self):
        with self.assertRaises(ErrorRespaldo):
            respaldar(self.db, self.media, self.d / "resp", extra=str(self.d / "no-existe"))

    def test_leer_config_de_servidor(self):
        f = self.d / "servidor.env"
        f.write_text("# comentario\nDATABASE_URL=postgres://a:b=c@h/db\n\nCONSULTORIO_MONEDA = USD\n", encoding="utf-8")
        self.assertEqual(leer_config(f), {"DATABASE_URL": "postgres://a:b=c@h/db", "CONSULTORIO_MONEDA": "USD"})
