"""Buscador de pacientes al crear una cita o un control (escribir en vez de elegir de una lista)."""

from django.urls import reverse

from apps.agenda.models import Cita
from apps.controles.models import Control
from apps.pacientes.models import Paciente
from apps.pacientes.views import BUSCAR_MAXIMO

from .test_pacientes_agenda import Base, a_las


class BuscarTests(Base):
    def buscar(self, q):
        r = self.client.get(reverse("pacientes:buscar"), {"q": q})
        self.assertEqual(r.status_code, 200)
        return r.json()

    def test_por_nombre_cedula_y_telefono(self):
        for q in ("gomez", "luis g", "9876543", "04127654"):
            datos = self.buscar(q)
            self.assertEqual([p["id"] for p in datos["resultados"]], [self.luis.pk], q)
        p = self.buscar("ana")["resultados"][0]
        self.assertEqual(p["nombre"], "Ana María Pérez")
        self.assertEqual(p["detalle"], "V-12345678 · 0414-123 4567")

    def test_pide_al_menos_dos_caracteres(self):
        self.assertEqual(self.buscar("a"), {"resultados": [], "hay_mas": False})

    def test_devuelve_pocos_aunque_haya_muchos(self):
        Paciente.objects.bulk_create(
            [Paciente(nombres=f"Paciente {i}", apellidos="Rodríguez") for i in range(BUSCAR_MAXIMO + 5)]
        )
        datos = self.buscar("rodriguez")
        self.assertEqual(len(datos["resultados"]), BUSCAR_MAXIMO)
        self.assertTrue(datos["hay_mas"])

    def test_no_muestra_inactivos(self):
        self.luis.activo = False
        self.luis.save()
        self.assertEqual(self.buscar("luis")["resultados"], [])

    def test_requiere_sesion(self):
        self.client.logout()
        r = self.client.get(reverse("pacientes:buscar"), {"q": "ana"})
        self.assertNotEqual(r.status_code, 200)


class NuevoRapidoTests(Base):
    def test_registra_con_lo_minimo(self):
        r = self.client.post(reverse("pacientes:nuevo_rapido"), {
            "nombres": " Carla ", "apellidos": "Díaz", "cedula": "v-555", "telefono": "0424 1112233", "email": "",
        })
        self.assertEqual(r.status_code, 201)
        carla = Paciente.objects.get(pk=r.json()["paciente"]["id"])
        self.assertEqual((carla.nombres, carla.cedula, carla.creado_por), ("Carla", "V-555", self.rec))
        self.assertEqual(r.json()["paciente"]["nombre"], "Carla Díaz")

    def test_cedula_repetida_dice_de_quien_es(self):
        r = self.client.post(reverse("pacientes:nuevo_rapido"), {"nombres": "X", "apellidos": "Y", "cedula": "v-12345678"})
        self.assertEqual(r.status_code, 400)
        self.assertIn("Ana María Pérez", " ".join(r.json()["errores"]))
        self.assertEqual(r.json()["existente"]["id"], self.ana.pk)
        self.assertEqual(Paciente.objects.count(), 2)

    def test_faltan_nombres(self):
        r = self.client.post(reverse("pacientes:nuevo_rapido"), {"apellidos": "Y"})
        self.assertEqual(r.status_code, 400)
        self.assertTrue(r.json()["errores"][0].startswith("Nombres"))

    def test_solo_post(self):
        self.assertEqual(self.client.get(reverse("pacientes:nuevo_rapido")).status_code, 405)


class FormularioCitaTests(Base):
    def test_nueva_cita_muestra_buscador_y_no_la_lista_de_todos(self):
        r = self.client.get(reverse("agenda:nueva"))
        self.assertContains(r, 'class="buscador-paciente"')
        self.assertContains(r, 'role="combobox"')
        self.assertNotContains(r, "Luis Gómez")  # no se cargan todos los pacientes en la página
        self.assertContains(r, "buscador-paciente.js")

    def test_paciente_ya_elegido_se_muestra(self):
        r = self.client.get(reverse("agenda:nueva"), {"paciente": self.ana.pk})
        self.assertContains(r, "Ana María Pérez")
        self.assertContains(r, f'value="{self.ana.pk}" class="bp-valor"')
        self.assertNotContains(r, "data-enfocar")

    def test_agendar_con_el_id_elegido(self):
        inicio = a_las(1, 9)
        r = self.client.post(reverse("agenda:nueva"), {
            "paciente": self.luis.pk, "profesional": self.odo.pk, "fecha": inicio.date().isoformat(),
            "hora": "09:00", "duracion": 30, "motivo": "Limpieza",
        })
        self.assertEqual(r.status_code, 302)
        self.assertEqual(Cita.objects.get().paciente, self.luis)

    def test_sin_paciente_avisa(self):
        r = self.client.post(reverse("agenda:nueva"), {
            "profesional": self.odo.pk, "fecha": a_las(1, 9).date().isoformat(), "hora": "09:00", "duracion": 30,
        })
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.context["form"].errors["paciente"])

    def test_nuevo_control_tambien_usa_el_buscador(self):
        self.client.force_login(self.odo)
        r = self.client.get(reverse("controles:nuevo"))
        self.assertContains(r, 'class="buscador-paciente"')
        self.assertEqual(Control.objects.count(), 0)


class OrdenTests(Base):
    def test_primero_quien_empieza_por_lo_escrito(self):
        blanco = Paciente.objects.create(nombres="Ana", apellidos="Blanco Gómez")
        r = self.client.get(reverse("pacientes:buscar"), {"q": "gomez"})
        self.assertEqual([p["id"] for p in r.json()["resultados"]], [self.luis.pk, blanco.pk])

    def test_cedula_exacta_primero(self):
        otro = Paciente.objects.create(nombres="Otro", apellidos="Z", cedula="V-1234567890")
        r = self.client.get(reverse("pacientes:buscar"), {"q": "12345678"})
        self.assertEqual([p["id"] for p in r.json()["resultados"]], [self.ana.pk, otro.pk])
