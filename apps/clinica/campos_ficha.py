"""Campos de la ficha clínica: antecedentes y examen clínico.

SUPUESTO: el consultorio todavía no ha compartido su ficha en papel. Estos
campos son los habituales de una historia odontológica y están pensados para
cambiarse cuando llegue la ficha real.

Cómo ajustarlos (no hace falta tocar la base de datos ni crear migraciones):

- Agregar un campo: añade un `Campo(...)` en la sección que corresponda.
- Quitar un campo: bórralo de la lista. Lo que ya se guardó con esa clave no
  se pierde (queda en la base), solo deja de mostrarse.
- Renombrar lo que se ve: cambia la `etiqueta`, nunca la `clave` (la clave es
  el nombre con el que se guardó el dato).
- Mover un campo de sección: muévelo de lista; la clave sigue igual.

Tipos de campo:
    "texto"        una línea
    "texto_largo"  varias líneas
    "si_no"        Sí / No, con una línea de detalle
    "opcion"       lista desplegable; define `opciones`
    "numero"       número (admite decimales)
    "fecha"        fecha

`alerta=True` hace que el dato aparezca en el aviso rojo de "Alerta médica"
arriba de toda la ficha: en un "si_no" cuando la respuesta es Sí, en los demás
cuando no está vacío. Por eso lo que deba avisar conviene hacerlo "si_no":
un texto como "ninguna" no dispararía la alerta por error.
"""

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Campo:
    clave: str
    etiqueta: str
    tipo: str = "texto"
    opciones: tuple = ()
    ayuda: str = ""
    alerta: bool = False
    # Solo para "si_no": texto de ayuda dentro del detalle, si el detalle es
    # obligatorio al responder Sí, y cómo se nombra en la alerta médica.
    detalle: str = "Detalle"
    detalle_obligatorio: bool = False
    etiqueta_alerta: str = ""


@dataclass(frozen=True)
class Seccion:
    titulo: str
    campos: list = field(default_factory=list)


SI_NO = "si_no"

# ------------------------------------------------------------ antecedentes

ANTECEDENTES = [
    Seccion("Motivo de consulta", [
        Campo("motivo_consulta", "Motivo de consulta", "texto_largo",
              ayuda="En palabras del paciente."),
        Campo("enfermedad_actual", "Enfermedad actual", "texto_largo",
              ayuda="Desde cuándo, cómo empezó, dolor, qué lo alivia o empeora."),
    ]),
    Seccion("Antecedentes médicos", [
        Campo("en_tratamiento_medico", "¿Está en tratamiento médico?", SI_NO),
        Campo("hipertension", "Hipertensión arterial", SI_NO, alerta=True),
        Campo("cardiopatia", "Enfermedad cardíaca", SI_NO, alerta=True,
              ayuda="Incluye soplos, válvulas, marcapasos, infarto."),
        Campo("diabetes", "Diabetes", SI_NO, alerta=True),
        Campo("coagulacion", "Problemas de coagulación o sangrado", SI_NO, alerta=True),
        Campo("anticoagulantes", "Toma anticoagulantes o antiagregantes", SI_NO, alerta=True),
        Campo("asma", "Asma o enfermedad respiratoria", SI_NO),
        Campo("epilepsia", "Epilepsia o convulsiones", SI_NO, alerta=True),
        Campo("hepatitis", "Hepatitis u otra enfermedad del hígado", SI_NO),
        Campo("renal", "Enfermedad renal", SI_NO),
        Campo("tiroides", "Enfermedad de tiroides", SI_NO),
        Campo("vih_its", "VIH u otra infección de transmisión", SI_NO),
        Campo("cancer", "Cáncer, radioterapia o quimioterapia", SI_NO, alerta=True),
        Campo("bifosfonatos", "Toma o tomó bifosfonatos (osteoporosis)", SI_NO, alerta=True),
        Campo("embarazo", "Embarazo o lactancia", SI_NO, alerta=True,
              ayuda="Si aplica, indica semanas de gestación."),
        Campo("cirugias", "Cirugías u hospitalizaciones", SI_NO),
        Campo("otros_antecedentes", "Otros antecedentes médicos", "texto_largo"),
        Campo("antecedentes_familiares", "Antecedentes familiares", "texto_largo"),
    ]),
    Seccion("Alergias", [
        Campo("alergias", "¿Tiene alguna alergia?", SI_NO, alerta=True, etiqueta_alerta="Alergia",
              detalle="¿A qué? Medicamentos, anestésicos, látex, alimentos…", detalle_obligatorio=True,
              ayuda="La alerta médica sale solo si se marca Sí."),
        Campo("reaccion_anestesia", "Reacción previa a la anestesia local", SI_NO, alerta=True),
    ]),
    Seccion("Medicamentos", [
        Campo("medicamentos", "Medicamentos actuales", "texto_largo",
              ayuda="Nombre, dosis y para qué."),
    ]),
    Seccion("Hábitos", [
        Campo("fuma", "Fuma", "opcion", opciones=("No", "Sí", "Exfumador")),
        Campo("cigarrillos_dia", "Cigarrillos al día", "numero"),
        Campo("alcohol", "Consumo de alcohol", "opcion", opciones=("No", "Ocasional", "Frecuente")),
        Campo("bruxismo", "Bruxismo (aprieta o rechina los dientes)", SI_NO),
        Campo("onicofagia", "Se muerde las uñas u objetos", SI_NO),
        Campo("respiracion_bucal", "Respira por la boca", SI_NO),
        Campo("succion_digital", "Succión digital o chupón (niños)", SI_NO),
        Campo("cepillado", "Cepillado al día", "opcion", opciones=("0", "1", "2", "3 o más")),
        Campo("hilo_dental", "Usa hilo dental", "opcion", opciones=("No", "A veces", "Diario")),
        Campo("dieta_azucar", "Consumo de azúcar entre comidas", "opcion", opciones=("Bajo", "Medio", "Alto")),
    ]),
    Seccion("Antecedentes odontológicos", [
        Campo("ultima_visita", "Última visita al odontólogo", "texto", ayuda="Aproximada, p. ej. «hace 2 años»."),
        Campo("tratamientos_previos", "Tratamientos previos", "texto_largo",
              ayuda="Ortodoncia, endodoncias, extracciones, prótesis, implantes."),
        Campo("sangrado_encias", "Le sangran las encías", SI_NO),
        Campo("sensibilidad", "Sensibilidad dental", SI_NO),
        Campo("dolor_atm", "Dolor o ruidos en la mandíbula", SI_NO),
    ]),
]

# ---------------------------------------------------------- examen clínico

EXAMEN = [
    Seccion("Signos vitales", [
        Campo("presion_arterial", "Presión arterial", ayuda="p. ej. 120/80"),
        Campo("pulso", "Pulso (lpm)", "numero"),
        Campo("temperatura", "Temperatura (°C)", "numero"),
        Campo("peso", "Peso (kg)", "numero"),
    ]),
    Seccion("Examen extraoral", [
        Campo("cara_simetria", "Simetría facial", "opcion", opciones=("Simétrica", "Asimétrica")),
        Campo("perfil", "Perfil", "opcion", opciones=("Recto", "Convexo", "Cóncavo")),
        Campo("atm", "ATM", "texto", ayuda="Apertura, desviación, ruidos, dolor."),
        Campo("apertura_mm", "Apertura bucal máxima (mm)", "numero"),
        Campo("ganglios", "Ganglios", "texto"),
        Campo("musculos", "Músculos masticatorios", "texto"),
        Campo("labios", "Labios", "texto"),
        Campo("extraoral_otros", "Otros hallazgos extraorales", "texto_largo"),
    ]),
    Seccion("Examen intraoral", [
        Campo("mucosas", "Mucosa yugal y labial", "texto"),
        Campo("encias", "Encías", "texto", ayuda="Color, inflamación, recesiones, sangrado."),
        Campo("lengua", "Lengua", "texto"),
        Campo("piso_boca", "Piso de boca", "texto"),
        Campo("paladar", "Paladar duro y blando", "texto"),
        Campo("orofaringe", "Orofaringe", "texto"),
        Campo("frenillos", "Frenillos", "texto"),
        Campo("saliva", "Saliva", "opcion", opciones=("Normal", "Escasa", "Abundante", "Espesa")),
        Campo("higiene", "Higiene oral", "opcion", opciones=("Buena", "Regular", "Mala")),
        Campo("placa", "Placa bacteriana", "opcion", opciones=("Escasa", "Moderada", "Abundante")),
        Campo("calculo", "Cálculo", "opcion", opciones=("No", "Supragingival", "Subgingival", "Ambos")),
        Campo("intraoral_otros", "Otros hallazgos intraorales", "texto_largo"),
    ]),
    Seccion("Oclusión", [
        Campo("clase_molar", "Clase molar (Angle)", "opcion", opciones=("I", "II div. 1", "II div. 2", "III")),
        Campo("clase_canina", "Clase canina", "opcion", opciones=("I", "II", "III")),
        Campo("overjet_mm", "Resalte / overjet (mm)", "numero"),
        Campo("overbite_mm", "Sobremordida / overbite (mm)", "numero"),
        Campo("mordida", "Mordida", "texto", ayuda="Abierta, cruzada, borde a borde…"),
        Campo("linea_media", "Línea media", "texto"),
    ]),
    Seccion("Diagnóstico y plan", [
        Campo("diagnostico", "Diagnóstico", "texto_largo"),
        Campo("pronostico", "Pronóstico", "opcion", opciones=("Bueno", "Reservado", "Malo")),
        Campo("plan_sugerido", "Plan de tratamiento sugerido", "texto_largo"),
    ]),
]

# ---------------------------------------------------- hallazgos odontograma
#
# Los hallazgos del odontograma ya no están aquí: se editan en la pantalla
# "Hallazgos del odontograma" (modelo `HallazgoOdontograma`). La lista inicial
# está en la migración clinica/0009_cargar_hallazgos.py.


def todas_las_claves(secciones):
    return [c.clave for s in secciones for c in s.campos]
