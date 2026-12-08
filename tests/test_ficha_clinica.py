import shutil
import tempfile
from datetime import timedelta

from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from apps.clinica import odontograma
from apps.clinica.models import Antecedentes, Archivo, Evolucion, ExamenClinico, RegistroOdontograma
from apps.cuentas.models import RegistroAcceso, Rol, Usuario
from apps.pacientes.models import Paciente

MEDIA = tempfile.mkdtemp()
PNG = (b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x06\x00\x00\x00\x1f\x15\xc4"
       b"\x89\x00\x00\x00\rIDATx\x9cc\xf8\x0f\x00\x00\x01\x01\x00\x05\x18\xd8N\x00\x00\x00\x00IEND\xaeB`\x82")


@override_settings(MEDIA_ROOT=MEDIA)
class Base(TestCase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(MEDIA, ignore_errors=True)

    def setUp(self):
        self.odo = Usuario.objects.create_user("doc", password="x-clave-larga-1", rol=Rol.ODONTOLOGO)
        self.rec = Usuario.objects.create_user("rec", password="x-clave-larga-1", rol=Rol.RECEPCION)
        self.pac = Paciente.objects.create(nombres="Ana", apellidos="Pérez", cedula="V-1")
        self.client.force_login(self.odo)

    def url(self, nombre, *args):
        return reverse(f"clinica:{nombre}", args=[self.pac.pk, *args])


class RecepcionNoVeLaFichaTests(Base):
    def test_todas_las_pestanas_dan_403_a_recepcion(self):
        archivo = Archivo.objects.create(
            paciente=self.pac, archivo=SimpleUploadedFile("rx.png", PNG, "image/png"), creado_por=self.odo
        )
        self.client.force_login(self.rec)
        for nombre, args in [("ficha", []), ("antecedentes", []), ("antecedentes_historial", []),
                             ("examenes", []), ("examen_nuevo", []), ("odontograma", []),
                             ("evoluciones", []), ("archivos", []), ("archivo_ver", [archivo.pk])]:
            self.assertEqual(self.client.get(self.url(nombre, *args)).status_code, 403, nombre)
        r = self.client.post(self.url("antecedentes"), {"alergias": "x"})
        self.assertEqual(r.status_code, 403)
        self.assertFalse(Antecedentes.objects.exists())
        self.assertFalse(RegistroAcceso.objects.exists())

    def test_recepcion_no_ve_alertas_en_el_detalle(self):
        Antecedentes.objects.create(paciente=self.pac, datos={"alergias": "Penicilina"})
        self.client.force_login(self.rec)
        r = self.client.get(reverse("pacientes:detalle", args=[self.pac.pk]))
        self.assertNotContains(r, "Penicilina")
        self.assertNotContains(r, "Alerta médica")

    def test_cada_pestana_queda_en_el_registro_de_accesos(self):
        for nombre in ("ficha", "odontograma", "evoluciones", "archivos", "examenes"):
            self.client.get(self.url(nombre))
        self.assertEqual(RegistroAcceso.objects.filter(usuario=self.odo, paciente=self.pac).count(), 5)


class AntecedentesTests(Base):
    def test_guardar_crea_version_y_conserva_la_anterior(self):
        self.client.post(self.url("antecedentes"), {"motivo_consulta": "Dolor muela", "alergias": "si",
                                                   "alergias_detalle": "Penicilina",
                                                   "diabetes": "si", "diabetes_detalle": "Tipo 2"})
        self.client.post(self.url("antecedentes"), {"motivo_consulta": "Dolor muela", "alergias": "",
                                                   "diabetes": "si", "diabetes_detalle": "Tipo 2",
                                                   "fuma": "No"})
        self.assertEqual(Antecedentes.objects.count(), 2)
        vigente = Antecedentes.vigentes_de(self.pac)
        self.assertNotIn("alergias", vigente.datos)
        self.assertEqual(vigente.datos["fuma"], "No")
        primera = Antecedentes.objects.order_by("creado_en", "id").first()
        self.assertEqual(primera.datos["alergias_detalle"], "Penicilina")

    def test_sin_cambios_no_crea_version(self):
        datos = {"motivo_consulta": "Control"}
        self.client.post(self.url("antecedentes"), datos)
        self.client.post(self.url("antecedentes"), datos)
        self.assertEqual(Antecedentes.objects.count(), 1)

    def test_no_se_editan_ni_borran(self):
        a = Antecedentes.objects.create(paciente=self.pac, datos={"alergias": "Látex"})
        a.datos = {}
        with self.assertRaises(ValidationError):
            a.save()
        with self.assertRaises(ValidationError):
            a.delete()
        with self.assertRaises(ValidationError):
            Antecedentes.objects.all().delete()

    def test_alertas_salen_en_la_ficha(self):
        Antecedentes.objects.create(paciente=self.pac, datos={
            "alergias": "Penicilina", "anticoagulantes": "si", "anticoagulantes_detalle": "Warfarina",
            "asma": "si", "hipertension": "no",
        })
        r = self.client.get(self.url("ficha"))
        self.assertContains(r, "Alerta médica")
        self.assertContains(r, "Alergia: Penicilina")
        self.assertContains(r, "Warfarina")
        alertas = Antecedentes.vigentes_de(self.pac).alertas()
        self.assertFalse(any("Asma" in a for a in alertas))       # asma no está marcada como alerta
        self.assertFalse(any("Hipertensión" in a for a in alertas))  # respondió No

    def test_clave_que_ya_no_esta_configurada_no_se_pierde(self):
        Antecedentes.objects.create(paciente=self.pac, datos={"campo_viejo": "dato histórico"})
        self.client.post(self.url("antecedentes"), {"motivo_consulta": "Control"})
        self.assertEqual(Antecedentes.vigentes_de(self.pac).datos["campo_viejo"], "dato histórico")

    def test_formulario_de_paciente_ya_no_tiene_antecedentes(self):
        r = self.client.get(reverse("pacientes:editar", args=[self.pac.pk]))
        self.assertNotContains(r, 'name="alergias"')


class ExamenTests(Base):
    def test_nuevo_examen_parte_del_anterior_y_se_anula(self):
        self.client.post(self.url("examen_nuevo"), {"fecha": "2026-11-01", "higiene": "Mala", "pulso": "72"})
        ex = ExamenClinico.objects.get()
        self.assertEqual(ex.datos, {"higiene": "Mala", "pulso": "72"})
        r = self.client.get(self.url("examen_nuevo"))
        self.assertContains(r, '<option value="Mala" selected>')
        self.client.post(self.url("examen_anular", ex.pk), {"motivo": "Paciente equivocado"})
        ex.refresh_from_db()
        self.assertTrue(ex.anulado)
        self.assertContains(self.client.get(self.url("examenes")), "Paciente equivocado")

    def test_anular_sin_motivo_no_anula(self):
        ex = ExamenClinico.objects.create(paciente=self.pac, profesional=self.odo)
        self.client.post(self.url("examen_anular", ex.pk), {"motivo": ""})
        ex.refresh_from_db()
        self.assertFalse(ex.anulado)

    def test_no_se_anula_examen_de_otro_paciente(self):
        otro = Paciente.objects.create(nombres="Luis", apellidos="Gómez")
        ex = ExamenClinico.objects.create(paciente=otro, profesional=self.odo)
        r = self.client.post(self.url("examen_anular", ex.pk), {"motivo": "x"})
        self.assertEqual(r.status_code, 404)


class OdontogramaVistaTests(Base):
    def test_registrar_con_caras_y_anular(self):
        r = self.client.post(self.url("odontograma"), {
            "diente": "36", "caras_marcadas": ["O", "D", "M"], "tipo": "diagnostico", "hallazgo": "Caries",
        })
        self.assertEqual(r.status_code, 302)
        reg = RegistroOdontograma.objects.get()
        self.assertEqual((reg.diente, reg.caras, reg.creado_por), (36, "MOD", self.odo))
        self.client.post(self.url("odontograma_anular", reg.pk), {"motivo": "Era otra pieza"})
        reg.refresh_from_db()
        self.assertTrue(reg.anulado)

    def test_hallazgo_otro(self):
        self.client.post(self.url("odontograma"), {"diente": "11", "tipo": "diagnostico", "hallazgo": "otro",
                                                   "hallazgo_otro": "Fluorosis"})
        self.assertEqual(RegistroOdontograma.objects.get().hallazgo, "Fluorosis")
        r = self.client.post(self.url("odontograma"), {"diente": "11", "tipo": "diagnostico", "hallazgo": "otro"})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(RegistroOdontograma.objects.count(), 1)

    def test_diente_temporal_solo_si_la_denticion_lo_incluye(self):
        r = self.client.post(self.url("odontograma"), {"diente": "55", "tipo": "diagnostico", "hallazgo": "Caries"})
        self.assertEqual(r.status_code, 200)  # en permanente no existe el 55
        r = self.client.post(self.url("odontograma") + "?denticion=mixta",
                             {"diente": "55", "tipo": "diagnostico", "hallazgo": "Caries"})
        self.assertEqual(r.status_code, 302)

    def test_dibuja_todas_las_denticiones(self):
        for denticion, n in (("permanente", 32), ("temporal", 20), ("mixta", 52)):
            r = self.client.get(self.url("odontograma"), {"denticion": denticion})
            self.assertEqual(r.content.decode().count('class="diente"'), n, denticion)

    def test_version_de_un_dia_anterior_es_de_solo_lectura(self):
        ayer = timezone.now() - timedelta(days=1)
        r1 = RegistroOdontograma.objects.create(paciente=self.pac, diente=11, hallazgo="Caries", creado_en=ayer)
        r1.anular(self.odo, "Era una mancha")
        dia = timezone.localdate(ayer).isoformat()
        r = self.client.get(self.url("odontograma"), {"dia": dia})
        self.assertContains(r, "versión del")
        self.assertNotContains(r, 'id="registrar"')
        self.assertEqual([x.hallazgo for x in r.context["registros"]], ["Caries"])
        self.client.post(self.url("odontograma") + f"?dia={dia}",
                         {"diente": "21", "tipo": "diagnostico", "hallazgo": "Caries"})
        self.assertEqual(RegistroOdontograma.objects.count(), 1)


class OdontogramaDibujoTests(Base):
    def test_caras_segun_cuadrante(self):
        # Superior derecho: V arriba, mesial hacia la línea media (derecha de la pantalla).
        self.assertEqual(odontograma.posicion_de_caras(16),
                         {"arriba": "V", "abajo": "L", "izquierda": "D", "derecha": "M", "centro": "O"})
        # Inferior izquierdo: L arriba, mesial a la izquierda de la pantalla.
        self.assertEqual(odontograma.posicion_de_caras(36),
                         {"arriba": "L", "abajo": "V", "izquierda": "M", "derecha": "D", "centro": "O"})

    def test_lo_ultimo_manda_y_simbolos(self):
        regs = [
            RegistroOdontograma(diente=16, caras="O", tipo="diagnostico", hallazgo="Caries"),
            RegistroOdontograma(diente=16, caras="O", tipo="realizado", hallazgo="Obturación de resina"),
            RegistroOdontograma(diente=18, tipo="existente", hallazgo="Ausente"),
            RegistroOdontograma(diente=26, tipo="diagnostico", hallazgo="Necesita endodoncia"),
        ]
        res = odontograma.resumen_por_diente(regs)
        self.assertEqual(res[16]["caras"], {"O": odontograma.COLORES["realizado"]})
        self.assertEqual(res[18]["x"], odontograma.COLORES["existente"])
        self.assertEqual(res[26]["textos"], [("TC", odontograma.COLORES["diagnostico"])])
        self.assertEqual(res[26]["caras"], {})

    def test_hallazgo_escrito_a_mano_se_escapa(self):
        svg = odontograma.svg("permanente", [RegistroOdontograma(diente=11, tipo="diagnostico",
                                                                 hallazgo="<script>x</script>")])
        self.assertNotIn("<script>", svg)


class EvolucionesTests(Base):
    def test_registrar_y_anular(self):
        r = self.client.post(self.url("evoluciones"), {"fecha": "2026-12-01T10:30", "texto": "Resina 36 MOD"})
        self.assertEqual(r.status_code, 302)
        ev = Evolucion.objects.get()
        self.assertEqual((ev.profesional, ev.paciente), (self.odo, self.pac))
        self.client.post(self.url("evolucion_anular", ev.pk), {"motivo": "Paciente equivocado"})
        ev.refresh_from_db()
        self.assertTrue(ev.anulado)
        r = self.client.get(self.url("evoluciones"))
        self.assertContains(r, "Anulada")
        self.assertContains(r, "Resina 36 MOD")  # sigue visible


class ArchivosTests(Base):
    def test_subir_ver_y_anular(self):
        r = self.client.post(self.url("archivos"), {
            "tipo": "rx", "descripcion": "Periapical 36",
            "archivo": SimpleUploadedFile("rx36.png", PNG, "image/png"),
        })
        self.assertEqual(r.status_code, 302)
        a = Archivo.objects.get()
        r = self.client.get(self.url("archivo_ver", a.pk))
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r["Content-Type"], "image/png")
        self.assertIn("no-store", r["Cache-Control"])
        self.assertEqual(b"".join(r.streaming_content), PNG)
        self.client.post(self.url("archivo_anular", a.pk), {"motivo": "Rx de otro paciente"})
        a.refresh_from_db()
        self.assertTrue(a.anulado)

    def test_rechaza_tipos_no_permitidos(self):
        r = self.client.post(self.url("archivos"), {
            "tipo": "documento", "archivo": SimpleUploadedFile("virus.exe", b"MZ", "application/octet-stream"),
        })
        self.assertEqual(r.status_code, 200)
        self.assertFalse(Archivo.objects.exists())

    @override_settings(CLINICA_MAX_ARCHIVO_MB=0)
    def test_rechaza_archivos_grandes(self):
        self.client.post(self.url("archivos"), {
            "tipo": "rx", "archivo": SimpleUploadedFile("rx.png", PNG, "image/png"),
        })
        self.assertFalse(Archivo.objects.exists())

    def test_archivo_de_otro_paciente_da_404(self):
        otro = Paciente.objects.create(nombres="Luis", apellidos="Gómez")
        a = Archivo.objects.create(paciente=otro, archivo=SimpleUploadedFile("rx.png", PNG, "image/png"))
        self.assertEqual(self.client.get(self.url("archivo_ver", a.pk)).status_code, 404)


class DenticionPorEdadTests(Base):
    def edad(self, anos):
        hoy = timezone.localdate()
        self.pac.fecha_nacimiento = hoy.replace(year=hoy.year - anos) - timedelta(days=1)
        self.pac.save()

    def test_rangos_de_edad(self):
        for anos, esperada in ((2, "temporal"), (5, "temporal"), (6, "mixta"), (12, "mixta"), (13, "permanente"),
                               (40, "permanente")):
            self.edad(anos)
            self.assertEqual(self.pac.denticion_efectiva, esperada, anos)
            self.assertEqual(self.pac.denticion_origen, "edad")

    def test_sin_fecha_de_nacimiento_es_permanente_y_lo_avisa(self):
        self.assertEqual(self.pac.denticion_origen, "sin_fecha")
        r = self.client.get(self.url("odontograma"))
        self.assertEqual(r.content.decode().count('class="diente"'), 32)
        self.assertContains(r, "Falta la fecha de nacimiento")

    def test_el_odontograma_se_dibuja_segun_la_edad(self):
        for anos, n in ((4, 20), (8, 52), (30, 32)):
            self.edad(anos)
            r = self.client.get(self.url("odontograma"))
            self.assertEqual(r.content.decode().count('class="diente"'), n, anos)
        self.edad(8)
        self.assertContains(self.client.get(self.url("odontograma")), "Temporales")

    def test_nino_pequeno_registra_en_dientes_primarios(self):
        self.edad(4)
        r = self.client.post(self.url("odontograma"), {"diente": "55", "tipo": "diagnostico", "hallazgo": "Caries"})
        self.assertEqual(r.status_code, 302)
        r = self.client.post(self.url("odontograma"), {"diente": "16", "tipo": "diagnostico", "hallazgo": "Caries"})
        self.assertEqual(r.status_code, 200)

    def test_correccion_manual_y_volver_a_automatica(self):
        self.edad(5)
        self.client.post(self.url("odontograma_denticion"), {"denticion": "mixta"})
        self.pac.refresh_from_db()
        self.assertEqual((self.pac.denticion_efectiva, self.pac.denticion_origen), ("mixta", "manual"))
        self.assertContains(self.client.get(self.url("odontograma")), "fijada a mano")
        self.client.post(self.url("odontograma_denticion"), {"denticion": ""})
        self.pac.refresh_from_db()
        self.assertEqual((self.pac.denticion_efectiva, self.pac.denticion_origen), ("temporal", "edad"))

    def test_recepcion_no_cambia_la_denticion(self):
        self.client.force_login(self.rec)
        r = self.client.post(self.url("odontograma_denticion"), {"denticion": "temporal"})
        self.assertEqual(r.status_code, 403)
        self.pac.refresh_from_db()
        self.assertEqual(self.pac.denticion, "")


class HallazgosEditablesTests(Base):
    def test_la_lista_inicial_se_cargo(self):
        from apps.clinica.models import HallazgoOdontograma
        self.assertEqual(HallazgoOdontograma.objects.count(), 24)
        self.assertEqual(HallazgoOdontograma.objects.get(nombre="Corona").simbolo, "circulo")

    def test_agregar_hallazgo_y_usarlo_en_el_odontograma(self):
        r = self.client.post(reverse("clinica:hallazgo_nuevo"),
                             {"nombre": "Fluorosis", "simbolo": "texto", "abrev": "Fl", "orden": "5", "activo": "on"})
        self.assertEqual(r.status_code, 302)
        self.assertContains(self.client.get(self.url("odontograma"), {"diente": "11"}), 'value="Fluorosis"')
        self.client.post(self.url("odontograma"), {"diente": "11", "tipo": "diagnostico", "hallazgo": "Fluorosis"})
        self.assertIn(">Fl</text>", odontograma.svg("permanente", RegistroOdontograma.objects.all()))

    def test_abreviatura_obligatoria_si_solo_se_dibuja_texto(self):
        r = self.client.post(reverse("clinica:hallazgo_nuevo"), {"nombre": "Algo", "simbolo": "texto", "orden": "1"})
        self.assertEqual(r.status_code, 200)

    def test_nombre_repetido_o_reservado(self):
        for nombre in ("caries", "Otro"):
            r = self.client.post(reverse("clinica:hallazgo_nuevo"), {"nombre": nombre, "simbolo": "caras", "orden": "1"})
            self.assertEqual(r.status_code, 200, nombre)

    def test_desactivado_no_se_ofrece_pero_se_sigue_dibujando(self):
        from apps.clinica.models import HallazgoOdontograma
        RegistroOdontograma.objects.create(paciente=self.pac, diente=16, hallazgo="Ausente")
        h = HallazgoOdontograma.objects.get(nombre="Ausente")
        self.client.post(reverse("clinica:hallazgo_editar", args=[h.pk]),
                         {"nombre": "Ausente", "simbolo": "x", "orden": "1"})  # sin "activo"
        h.refresh_from_db()
        self.assertFalse(h.activo)
        self.assertNotContains(self.client.get(self.url("odontograma")), '<option value="Ausente">')
        self.assertEqual(odontograma.resumen_por_diente(RegistroOdontograma.objects.all())[16]["x"],
                         odontograma.COLORES["diagnostico"])

    def test_no_se_renombra_si_esta_en_uso(self):
        from apps.clinica.models import HallazgoOdontograma
        RegistroOdontograma.objects.create(paciente=self.pac, diente=16, hallazgo="Caries")
        h = HallazgoOdontograma.objects.get(nombre="Caries")
        self.client.post(reverse("clinica:hallazgo_editar", args=[h.pk]),
                         {"nombre": "Lesión cariosa", "simbolo": "caras", "orden": "1", "activo": "on"})
        h.refresh_from_db()
        self.assertEqual(h.nombre, "Caries")
        libre = HallazgoOdontograma.objects.get(nombre="Supernumerario")
        self.client.post(reverse("clinica:hallazgo_editar", args=[libre.pk]),
                         {"nombre": "Diente supernumerario", "simbolo": "texto", "abrev": "Sn", "orden": "1",
                          "activo": "on"})
        libre.refresh_from_db()
        self.assertEqual(libre.nombre, "Diente supernumerario")

    def test_no_se_borra(self):
        from apps.clinica.models import HallazgoOdontograma
        with self.assertRaises(ValidationError):
            HallazgoOdontograma.objects.first().delete()

    def test_recepcion_no_edita_hallazgos(self):
        self.client.force_login(self.rec)
        self.assertEqual(self.client.get(reverse("clinica:hallazgos")).status_code, 403)
        r = self.client.post(reverse("clinica:hallazgo_nuevo"), {"nombre": "X", "simbolo": "caras", "orden": "1"})
        self.assertEqual(r.status_code, 403)


class AlergiasSiNoTests(Base):
    def guardar(self, **datos):
        return self.client.post(self.url("antecedentes"), datos)

    def test_no_tiene_alergias_no_sale_alerta(self):
        self.guardar(alergias="no")
        r = self.client.get(self.url("ficha"))
        self.assertNotContains(r, "Alerta médica")
        self.assertContains(r, "¿Tiene alguna alergia?")

    def test_si_tiene_alergias_sale_alerta_con_el_detalle(self):
        self.guardar(alergias="si", alergias_detalle="Penicilina y látex")
        self.assertEqual(Antecedentes.vigentes_de(self.pac).alertas(), ["Alergia: Penicilina y látex"])

    def test_si_sin_decir_a_que_no_se_guarda(self):
        r = self.guardar(alergias="si")
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "Indica cuál.")
        self.assertFalse(Antecedentes.objects.exists())

    def test_texto_de_antes_se_interpreta(self):
        for texto, alertas in (("Ninguna", []), ("niega.", []), ("Penicilina", ["Alergia: Penicilina"])):
            a = Antecedentes(paciente=self.pac, datos={"alergias": texto})
            self.assertEqual(a.alertas(), alertas, texto)

    def test_formulario_convierte_el_texto_de_antes(self):
        Antecedentes.objects.create(paciente=self.pac, datos={"alergias": "Penicilina"})
        r = self.client.get(self.url("antecedentes"))
        self.assertContains(r, 'value="Penicilina"')
        self.assertEqual(r.context["form"]["alergias"].value(), "si")


class ColorHallazgoTests(Base):
    def test_sin_color_propio_se_pinta_segun_el_tipo(self):
        regs = [RegistroOdontograma(diente=16, caras="O", tipo="realizado", hallazgo="Caries")]
        self.assertEqual(odontograma.resumen_por_diente(regs)[16]["caras"]["O"], odontograma.COLORES["realizado"])

    def test_color_propio_manda_sobre_el_tipo(self):
        from apps.clinica.models import HallazgoOdontograma
        h = HallazgoOdontograma.objects.get(nombre="Ausente")
        r = self.client.post(reverse("clinica:hallazgo_editar", args=[h.pk]),
                             {"nombre": "Ausente", "simbolo": "x", "color": "#1f2937", "orden": "1", "activo": "on"})
        self.assertEqual(r.status_code, 302)
        RegistroOdontograma.objects.create(paciente=self.pac, diente=18, tipo="diagnostico", hallazgo="Ausente")
        self.assertEqual(odontograma.resumen_por_diente(RegistroOdontograma.objects.all())[18]["x"], "#1f2937")
        resp = self.client.get(self.url("odontograma"))
        self.assertContains(resp, 'class="punto" style="background:#1f2937"')
        self.assertContains(self.client.get(reverse("clinica:hallazgos")), "Negro")

    def test_color_fuera_de_la_lista_no_se_acepta(self):
        r = self.client.post(reverse("clinica:hallazgo_nuevo"),
                             {"nombre": "Raro", "simbolo": "caras", "color": "#ff00ff", "orden": "1", "activo": "on"})
        self.assertEqual(r.status_code, 200)


class MalEstadoTests(Base):
    def test_azul_con_borde_rojo_en_caras_y_diente_completo(self):
        from apps.clinica.models import HallazgoOdontograma
        self.assertEqual(HallazgoOdontograma.objects.get(nombre="Restauración en mal estado").color, "azul-rojo")
        regs = [RegistroOdontograma(diente=16, caras="O", tipo="diagnostico", hallazgo="Restauración en mal estado"),
                RegistroOdontograma(diente=26, caras="", tipo="diagnostico", hallazgo="Restauración en mal estado")]
        svg = odontograma.svg("permanente", regs)
        # 16 O: la cara oclusal y el borde oclusal en la vista vestibular (2);
        # 26 entero: 5 caras en la vista oclusal y 4 en la vestibular (la L no se ve de frente).
        self.assertEqual(svg.count("stroke:#d92d20"), 2 + 9)
        self.assertEqual(odontograma.resumen_por_diente(regs)[26]["caras"],
                         {c: "azul-rojo" for c in "MODVL"})

    def test_se_elige_en_la_pantalla_y_sale_en_la_tabla(self):
        r = self.client.post(reverse("clinica:hallazgo_nuevo"), {
            "nombre": "Obturación filtrada", "simbolo": "caras", "color": "azul-rojo", "orden": "1",
            "activo": "on"})
        self.assertEqual(r.status_code, 302)
        self.client.post(self.url("odontograma"), {"diente": "36", "caras_marcadas": ["O"], "tipo": "diagnostico",
                                                   "hallazgo": "Obturación filtrada"})
        resp = self.client.get(self.url("odontograma"))
        self.assertContains(resp, "box-shadow:inset 0 0 0 2px #d92d20")
        self.assertContains(self.client.get(reverse("clinica:hallazgos")), "muestra-mal-estado")
