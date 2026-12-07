"""Cabecera del paciente: foto o iniciales, contacto, datos clave y pestañas."""

import shutil
import tempfile
from datetime import timedelta

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from apps.agenda.models import Cita, EstadoCita
from apps.clinica.models import Antecedentes
from apps.cuentas.models import Rol, Usuario
from apps.pacientes.models import Paciente

PNG = (b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x06\x00\x00\x00\x1f\x15\xc4\x89"
       b"\x00\x00\x00\rIDATx\x9cc\xf8\x0f\x00\x00\x01\x01\x00\x05\x18\xd8N\x00\x00\x00\x00IEND\xaeB`\x82")


class Base(TestCase):
    def setUp(self):
        self.media = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.media, ignore_errors=True)
        ajuste = override_settings(MEDIA_ROOT=self.media)
        ajuste.enable()
        self.addCleanup(ajuste.disable)
        self.dra = Usuario.objects.create_user("dra", password="x-clave-larga-1", rol=Rol.ODONTOLOGO,
                                               first_name="Daniela", last_name="Iucci")
        self.otro = Usuario.objects.create_user("otro", password="x-clave-larga-1", rol=Rol.ODONTOLOGO,
                                                first_name="Pedro", last_name="Mora")
        self.rec = Usuario.objects.create_user("rec", password="x-clave-larga-1", rol=Rol.RECEPCION)
        self.pac = Paciente.objects.create(nombres="Rachel", apellidos="Cohen Méndez", telefono="0414-456 9098",
                                           email="rachel@example.com")
        Antecedentes.objects.create(paciente=self.pac, datos={"alergias": "si", "alergias_detalle": "Penicilina"})
        ahora = timezone.now()
        Cita.objects.create(paciente=self.pac, profesional=self.dra, estado=EstadoCita.ATENDIDA,
                            inicio=ahora - timedelta(days=10), fin=ahora - timedelta(days=10, hours=-1))
        # Cancelada más reciente: no cuenta como última cita ni decide el tratante.
        Cita.objects.create(paciente=self.pac, profesional=self.otro, estado=EstadoCita.CANCELADA,
                            inicio=ahora - timedelta(days=2), fin=ahora - timedelta(days=2, hours=-1))
        self.proxima = Cita.objects.create(paciente=self.pac, profesional=self.dra,
                                           inicio=ahora + timedelta(days=5), fin=ahora + timedelta(days=5, hours=1))

    def ver(self, usuario, nombre="pacientes:detalle"):
        self.client.force_login(usuario)
        r = self.client.get(reverse(nombre, args=[self.pac.pk]))
        self.assertEqual(r.status_code, 200)
        return r


class CabeceraTests(Base):
    def test_datos_clave_y_contacto(self):
        r = self.ver(self.rec)
        self.assertContains(r, 'class="cabecera-paciente"')
        self.assertContains(r, "Historia N.º 00001".replace("00001", self.pac.historia))
        self.assertContains(r, ">RC<")  # iniciales sin foto
        self.assertContains(r, 'href="tel:+584144569098"')
        self.assertContains(r, 'href="https://wa.me/584144569098"')
        self.assertContains(r, 'href="mailto:rachel@example.com"')
        self.assertEqual(r.context["tratante"], self.dra)
        self.assertEqual(r.context["proxima"], self.proxima)
        self.assertEqual(r.context["ultima"].estado, EstadoCita.ATENDIDA)

    def test_recepcion_no_ve_alerta_ni_pestanas_clinicas(self):
        r = self.ver(self.rec)
        self.assertNotContains(r, "Penicilina")
        self.assertNotContains(r, reverse("clinica:odontograma", args=[self.pac.pk]))
        self.assertContains(r, reverse("caja:cuenta", args=[self.pac.pk]))

    def test_odontologo_ve_alerta_y_pestanas(self):
        r = self.ver(self.dra)
        self.assertContains(r, "Alergia: Penicilina", count=1)
        self.assertContains(r, reverse("clinica:odontograma", args=[self.pac.pk]))

    def test_cabecera_en_la_ficha_y_estado_de_cuenta(self):
        r = self.ver(self.dra, "clinica:ficha")
        self.assertContains(r, 'class="cabecera-paciente"')
        self.assertContains(r, "Alergia: Penicilina")
        r = self.ver(self.rec, "caja:cuenta")
        self.assertContains(r, 'class="cabecera-paciente"')
        self.assertNotContains(r, "Penicilina")
        r = self.ver(self.dra, "caja:cuenta")
        self.assertContains(r, "Alergia: Penicilina", count=1)

    def test_pestanas_con_flechas_en_vez_de_barras(self):
        r = self.ver(self.dra)
        self.assertContains(r, 'class="pestanas-envoltura"')
        self.assertContains(r, 'aria-label="Ver más pestañas"')
        self.assertContains(r, "js/pestanas.js")

    def test_sin_telefono_ni_correo(self):
        self.pac.telefono = ""
        self.pac.email = ""
        self.pac.save()
        r = self.ver(self.rec)
        self.assertNotContains(r, "tel:")
        self.assertNotContains(r, "wa.me")
        self.assertContains(r, "Sin teléfono")

    def test_titulo_de_la_pagina_sin_html(self):
        r = self.ver(self.rec)
        titulo = r.content.decode().split("<title>")[1].split("</title>")[0]
        self.assertNotIn("<", titulo)


class FotoTests(Base):
    def subir(self, nombre="cara.png", contenido=PNG):
        self.client.force_login(self.rec)
        datos = {"nombres": self.pac.nombres, "apellidos": self.pac.apellidos, "telefono": self.pac.telefono,
                 "activo": "on", "foto": SimpleUploadedFile(nombre, contenido, content_type="image/png")}
        return self.client.post(reverse("pacientes:editar", args=[self.pac.pk]), datos)

    def test_subir_y_ver_foto(self):
        r = self.subir()
        self.assertRedirects(r, reverse("pacientes:detalle", args=[self.pac.pk]))
        self.pac.refresh_from_db()
        self.assertTrue(self.pac.foto.name.startswith("pacientes/fotos/"))
        r = self.ver(self.rec)
        self.assertContains(r, reverse("pacientes:foto", args=[self.pac.pk]))
        r = self.client.get(reverse("pacientes:foto", args=[self.pac.pk]))
        self.assertEqual(r["Content-Type"], "image/png")
        self.assertEqual(b"".join(r.streaming_content), PNG)

    def test_solo_imagenes(self):
        r = self.subir("virus.exe")
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "JPG, PNG o WEBP")

    def test_foto_requiere_sesion(self):
        self.subir()
        self.client.logout()
        r = self.client.get(reverse("pacientes:foto", args=[self.pac.pk]))
        self.assertEqual(r.status_code, 302)

    def test_sin_foto_da_404(self):
        self.client.force_login(self.rec)
        self.assertEqual(self.client.get(reverse("pacientes:foto", args=[self.pac.pk])).status_code, 404)
