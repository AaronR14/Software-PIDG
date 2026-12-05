"""Anexos clínicos por especialidad: endodoncia, periodoncia, ortodoncia, cirugía y rehabilitación.

Un anexo cuelga de una evolución (la sesión en que se hizo) y guarda los datos
propios de la especialidad. Igual que la ficha, los campos viven en JSON y se
ajustan aquí sin migraciones: cambia la `etiqueta` o las `opciones` cuando
quieras, pero nunca la `clave` (es el nombre con el que se guardó el dato).

Además de los tipos de `campos_ficha` ("texto", "texto_largo", "si_no",
"opcion", "numero", "fecha") los anexos usan:
    "varias"   casillas: se pueden marcar varias opciones

Tablas especiales (no son campos sueltos):
    conductos=True        tabla de conductos con longitudes de trabajo (endodoncia)
    periodontograma=True  periodontograma completo (periodoncia)

Cada anexo (tipo + diente) es un solo ítem que se actualiza: «Actualizar» abre
el formulario con todo lo anotado y guarda una versión nueva (la vieja queda en
el historial del anexo).
"""

from dataclasses import dataclass, field

from .campos_ficha import SI_NO, Campo, Seccion

VARIAS = "varias"

# ---------------------------------------------------------------- endodoncia
#
# Diagnóstico con la terminología de la AAE (consenso 2009, publicada en 2013),
# que es la vigente. La AAE y la ESE publicaron en 2025 una propuesta de
# actualización (p. ej. «pulpitis leve / severa») que todavía no es oficial.

DX_PULPAR_AAE = (
    "Pulpa normal",
    "Pulpitis reversible",
    "Pulpitis irreversible sintomática",
    "Pulpitis irreversible asintomática",
    "Necrosis pulpar",
    "Previamente tratado",
    "Terapia previamente iniciada",
)

DX_PERIAPICAL_AAE = (
    "Tejidos apicales normales",
    "Periodontitis apical sintomática",
    "Periodontitis apical asintomática",
    "Absceso apical agudo",
    "Absceso apical crónico",
    "Osteítis condensante",
)

RESPUESTA_TERMICA = (
    "Normal (responde y cede al retirar el estímulo)",
    "Exagerada que cede rápido",
    "Exagerada y persistente (más de 10 s)",
    "Retardada",
    "Sin respuesta",
    "No realizada",
)

PERCUSION = ("Negativa", "Positiva leve", "Positiva", "No realizada")

ENDODONCIA = [
    Seccion("Motivo y dolor", [
        Campo("motivo", "Motivo de consulta o referencia", "texto_largo",
              ayuda="En palabras del paciente, o quién lo refiere y por qué."),
        Campo("dolor", "Dolor", SI_NO, ayuda="En el detalle: cómo lo describe el paciente."),
        Campo("dolor_evolucion", "Tiempo de evolución", ayuda="p. ej. 3 días, 2 semanas."),
        Campo("dolor_aparicion", "Aparición", "opcion", opciones=("Provocado", "Espontáneo", "Espontáneo y provocado")),
        Campo("dolor_intensidad", "Intensidad (0 a 10)", "numero", ayuda="Escala visual analógica: 0 sin dolor, 10 el peor."),
        Campo("dolor_caracter", "Carácter", "opcion", opciones=("Agudo / punzante", "Sordo", "Pulsátil", "Irradiado")),
        Campo("dolor_duracion", "Duración tras el estímulo", "opcion",
              opciones=("Cede al retirar el estímulo", "Persiste segundos", "Persiste minutos u horas", "Continuo")),
        Campo("dolor_localizacion", "Localización", "opcion", opciones=("Localizado", "Difuso", "Referido")),
        Campo("dolor_desencadenantes", "Lo provoca o aumenta", VARIAS,
              opciones=("Frío", "Calor", "Dulce", "Masticar / morder", "Al acostarse", "Al agacharse")),
        Campo("dolor_nocturno", "Lo despierta de noche", SI_NO),
        Campo("dolor_alivio", "Qué lo alivia", ayuda="Frío, analgésicos (cuál y dosis), nada."),
    ]),
    Seccion("Examen clínico del diente", [
        Campo("caries", "Caries", "opcion",
              opciones=("No", "Superficial", "Media", "Profunda", "Con exposición pulpar")),
        Campo("restauracion", "Restauración presente", ayuda="Tipo y estado: resina, amalgama, corona, filtrada…"),
        Campo("fractura", "Fractura o fisura", "opcion",
              opciones=("No", "Fisura (diente fisurado)", "Fractura coronaria sin exposición pulpar",
                        "Fractura coronaria con exposición pulpar", "Fractura corono-radicular",
                        "Fractura radicular vertical")),
        Campo("cambio_color", "Cambio de color de la corona", SI_NO),
        Campo("tumefaccion", "Tumefacción", "opcion",
              opciones=("No", "Intraoral localizada", "Extraoral / difusa (celulitis)")),
        Campo("fistula", "Fístula (tracto sinusal)", SI_NO,
              ayuda="En el detalle: dónde está y si se trazó con cono de gutapercha."),
        Campo("movilidad", "Movilidad", "opcion", opciones=("0", "1", "2", "3")),
        Campo("sondaje_max", "Sondaje periodontal máximo (mm)", "numero",
              ayuda="Una bolsa profunda y estrecha sugiere fractura vertical o lesión endoperiodontal."),
        Campo("tratamiento_previo", "Tratamiento endodóntico previo", "opcion",
              opciones=("No", "Iniciado (acceso o pulpectomía)", "Endodoncia terminada")),
    ]),
    Seccion("Pruebas de sensibilidad y periapicales", [
        Campo("prueba_frio", "Prueba al frío", "opcion", opciones=RESPUESTA_TERMICA),
        Campo("prueba_calor", "Prueba al calor", "opcion", opciones=RESPUESTA_TERMICA),
        Campo("prueba_electrica", "Prueba eléctrica", ayuda="Valor del diente y del diente control."),
        Campo("percusion_vertical", "Percusión vertical", "opcion", opciones=PERCUSION),
        Campo("percusion_horizontal", "Percusión horizontal", "opcion", opciones=PERCUSION),
        Campo("palpacion", "Palpación apical", "opcion",
              opciones=("Normal", "Sensible", "Con tumefacción", "No realizada")),
        Campo("prueba_mordida", "Prueba de mordida", "opcion",
              opciones=("Negativa", "Dolor al morder", "Dolor al soltar (sugiere fisura)", "No realizada")),
        Campo("diente_control", "Diente control", ayuda="Diente sano con el que se comparó, p. ej. 25."),
    ]),
    Seccion("Hallazgos radiográficos", [
        Campo("rx_tipo", "Imágenes", VARIAS,
              opciones=("Periapical", "Aleta de mordida", "Panorámica", "Tomografía (CBCT)")),
        Campo("rx_camara", "Cámara pulpar", "opcion",
              opciones=("Normal", "Estrecha / calcificada", "Nódulos pulpares", "Comunicada con caries")),
        Campo("rx_raices", "Raíces y conductos", ayuda="Número, curvaturas, calcificaciones, ápice abierto."),
        Campo("rx_ligamento", "Espacio del ligamento periodontal", "opcion", opciones=("Normal", "Ensanchado")),
        Campo("rx_lamina_dura", "Lámina dura", "opcion", opciones=("Intacta", "Interrumpida")),
        Campo("rx_lesion", "Lesión periapical", "opcion",
              opciones=("No", "Radiolúcida", "Radiopaca (osteítis condensante)", "Mixta")),
        Campo("rx_lesion_tamano", "Tamaño de la lesión (mm)"),
        Campo("rx_reabsorcion", "Reabsorción", "opcion",
              opciones=("No", "Interna", "Externa", "Cervical invasiva", "Apical")),
        Campo("rx_otros", "Otros hallazgos", "texto_largo"),
    ]),
    Seccion("Diagnóstico (terminología AAE)", [
        Campo("dx_pulpar", "Diagnóstico pulpar", "opcion", opciones=DX_PULPAR_AAE),
        Campo("dx_periapical", "Diagnóstico periapical", "opcion", opciones=DX_PERIAPICAL_AAE),
        Campo("dx_complementario", "Diagnóstico complementario",
              ayuda="Lesión endoperiodontal, diente fisurado, traumatismo, reabsorción…"),
        Campo("pronostico", "Pronóstico", "opcion", opciones=("Favorable", "Reservado", "Desfavorable")),
    ]),
    Seccion("Tratamiento de esta sesión", [
        Campo("tratamiento", "Tratamiento", "opcion",
              opciones=("Recubrimiento pulpar indirecto", "Recubrimiento pulpar directo", "Pulpotomía parcial",
                        "Pulpotomía", "Tratamiento de conductos (pulpectomía)",
                        "Tratamiento de conductos (necropulpectomía)", "Retratamiento", "Apexificación",
                        "Endodoncia regenerativa", "Cirugía apical", "Urgencia (apertura / drenaje)",
                        "Referido a otro especialista")),
        Campo("sesion", "Sesión", "opcion", opciones=("Única", "Primera", "Intermedia", "Final (obturación)")),
        Campo("anestesia", "Anestesia", ayuda="Técnica, anestésico y cartuchos."),
        Campo("aislamiento", "Aislamiento", "opcion", opciones=("Absoluto (dique de goma)", "Relativo")),
        Campo("etapas", "Se hizo", VARIAS,
              opciones=("Acceso", "Localización de conductos", "Permeabilización", "Conductometría",
                        "Instrumentación", "Medicación intraconducto", "Obturación", "Restauración provisional",
                        "Drenaje")),
        Campo("instrumentacion", "Instrumentación", "opcion", opciones=("Manual", "Rotatoria", "Reciprocante", "Mixta")),
        Campo("sistema", "Sistema de limas", ayuda="p. ej. ProTaper Gold, WaveOne Gold, Reciproc Blue."),
        Campo("irrigacion", "Irrigación", VARIAS,
              opciones=("Hipoclorito de sodio", "EDTA 17 %", "Clorhexidina 2 %", "Suero fisiológico")),
        Campo("hipoclorito_pct", "Concentración del hipoclorito (%)", "numero"),
        Campo("activacion", "Activación del irrigante", "opcion",
              opciones=("Ninguna", "Ultrasónica", "Sónica", "Manual dinámica")),
        Campo("medicacion", "Medicación intraconducto", "opcion", opciones=("Ninguna", "Hidróxido de calcio", "Otra")),
        Campo("obturacion_tecnica", "Técnica de obturación", "opcion",
              opciones=("Condensación lateral", "Cono único", "Onda continua / termoplastificada",
                        "Gutapercha con portador", "Otra")),
        Campo("cemento", "Cemento sellador", "opcion",
              opciones=("Resina epóxica (tipo AH Plus)", "Biocerámico", "Óxido de zinc-eugenol",
                        "Hidróxido de calcio", "Otro")),
        Campo("obturacion_rx", "Obturación en la Rx", "opcion",
              opciones=("Adecuada", "Corta (más de 2 mm del ápice)", "Sobreextendida", "Con espacios")),
        Campo("provisional", "Restauración provisional", "opcion",
              opciones=("Ionómero de vidrio", "Provisional tipo Cavit", "Resina", "Otra")),
        Campo("complicaciones", "Complicaciones", VARIAS,
              opciones=("Instrumento separado", "Perforación", "Escalón / transporte", "Conducto no negociable",
                        "Extrusión de hipoclorito", "Enfisema", "Sobreobturación")),
        Campo("restauracion_indicada", "Restauración definitiva indicada", "opcion",
              opciones=("Resina", "Incrustación / onlay", "Corona", "Perno y corona", "Por definir")),
        Campo("indicaciones", "Indicaciones y medicación", "texto_largo"),
    ]),
]

# Opciones sugeridas para la tabla de conductos (se puede escribir otro).
NOMBRES_CONDUCTO = ("Único", "V", "P", "L", "M", "D", "MV", "MV2", "DV", "ML", "DL")
METODOS_LONGITUD = ("Localizador", "Radiográfico", "Localizador y Rx")
COLUMNAS_CONDUCTO = [
    # clave, etiqueta, tipo, ayuda
    ("nombre", "Conducto", "texto", "MV, MV2, DV, P…"),
    ("referencia", "Referencia", "texto", "Punto oclusal, p. ej. cúspide MV"),
    ("long_aparente", "Long. aparente (mm)", "numero", ""),
    ("long_trabajo", "Long. de trabajo (mm)", "numero", ""),
    ("metodo", "Método", "opcion", ""),
    ("lima_inicial", "Lima apical inicial", "texto", "p. ej. 15"),
    ("lima_final", "Lima apical maestra", "texto", "p. ej. 35/.04"),
    ("cono", "Cono maestro", "texto", ""),
]
FILAS_CONDUCTO = 5

# ---------------------------------------------------------------- periodoncia

PERIODONCIA = [
    Seccion("Registro", [
        Campo("momento", "Momento", "opcion",
              opciones=("Examen inicial", "Reevaluación", "Mantenimiento periodontal")),
        Campo("fenotipo", "Fenotipo gingival", "opcion", opciones=("Fino", "Grueso")),
        Campo("factores", "Factores de riesgo y locales", VARIAS,
              opciones=("Tabaquismo", "Diabetes", "Placa / higiene deficiente", "Cálculo",
                        "Restauraciones desajustadas", "Apiñamiento", "Trauma oclusal / bruxismo", "Estrés")),
        Campo("rx_perdida_osea", "Pérdida ósea radiográfica", "texto_largo",
              ayuda="% de la longitud radicular en el diente más afectado; patrón horizontal o vertical."),
        Campo("dientes_perdidos_perio", "Dientes perdidos por periodontitis", "numero"),
    ]),
    Seccion("Diagnóstico (clasificación AAP/EFP 2017)", [
        Campo("condicion", "Condición", "opcion",
              opciones=("Salud periodontal", "Gingivitis inducida por placa", "Enfermedad gingival no inducida por placa",
                        "Periodontitis", "Enfermedad periodontal necrosante",
                        "Periodontitis como manifestación de enfermedad sistémica", "Absceso periodontal",
                        "Lesión endoperiodontal", "Condición mucogingival / recesiones")),
        Campo("estadio", "Estadio", "opcion",
              opciones=("I (NIC 1-2 mm)", "II (NIC 3-4 mm)", "III (NIC ≥ 5 mm, hasta 4 dientes perdidos)",
                        "IV (NIC ≥ 5 mm, 5 o más dientes perdidos o rehabilitación compleja)")),
        Campo("extension", "Extensión", "opcion",
              opciones=("Localizada (menos del 30 % de los dientes)", "Generalizada (30 % o más)",
                        "Patrón molar-incisivo")),
        Campo("grado", "Grado", "opcion",
              opciones=("A (progresión lenta)", "B (progresión moderada)", "C (progresión rápida)")),
        Campo("diagnostico_texto", "Diagnóstico escrito", "texto_largo",
              ayuda="p. ej. Periodontitis estadio III, generalizada, grado B."),
        Campo("pronostico", "Pronóstico general", "opcion", opciones=("Bueno", "Reservado", "Malo")),
    ]),
    Seccion("Tratamiento", [
        Campo("paso", "Paso de tratamiento", "opcion",
              opciones=("Paso 1: control de placa y factores de riesgo", "Paso 2: raspado y alisado radicular",
                        "Paso 3: cirugía periodontal", "Paso 4: mantenimiento")),
        Campo("cuadrantes", "Zona tratada", VARIAS, opciones=("Cuadrante 1", "Cuadrante 2", "Cuadrante 3",
                                                           "Cuadrante 4", "Boca completa")),
        Campo("procedimiento", "Procedimiento", "texto_largo",
              ayuda="Instrumental (ultrasonido, curetas), dientes, cirugía realizada."),
        Campo("anestesia", "Anestesia", ayuda="Técnica, anestésico y cartuchos."),
        Campo("coadyuvantes", "Coadyuvantes", ayuda="Clorhexidina, antibióticos (cuál y dosis)…"),
        Campo("instrucciones_higiene", "Instrucciones de higiene", ayuda="Técnica de cepillado, cepillos interdentales…"),
        Campo("proximo_control", "Próxima reevaluación o mantenimiento", ayuda="p. ej. en 3 meses."),
    ]),
]

# ---------------------------------------------------------------- ortodoncia

CLASE_MOLAR = ("I", "II", "III", "No registrable")

ORTODONCIA_INICIO = [
    Seccion("Análisis facial", [
        Campo("patron_facial", "Patrón facial", "opcion", opciones=("Mesofacial", "Dolicofacial", "Braquifacial")),
        Campo("perfil", "Perfil", "opcion", opciones=("Recto", "Convexo", "Cóncavo")),
        Campo("simetria", "Simetría", "opcion", opciones=("Simétrico", "Asimétrico")),
        Campo("sonrisa", "Sonrisa", "opcion", opciones=("Normal", "Gingival", "Baja (poca exposición)")),
        Campo("competencia_labial", "Competencia labial", "opcion", opciones=("Competente", "Incompetente")),
    ]),
    Seccion("Análisis dental y oclusal", [
        Campo("denticion", "Dentición", "opcion", opciones=("Primaria", "Mixta", "Permanente")),
        Campo("clase_molar_der", "Clase molar derecha", "opcion", opciones=CLASE_MOLAR),
        Campo("clase_molar_izq", "Clase molar izquierda", "opcion", opciones=CLASE_MOLAR),
        Campo("clase_canina_der", "Clase canina derecha", "opcion", opciones=CLASE_MOLAR),
        Campo("clase_canina_izq", "Clase canina izquierda", "opcion", opciones=CLASE_MOLAR),
        Campo("overjet", "Resalte / overjet (mm)", "numero", ayuda="Negativo = mordida cruzada anterior."),
        Campo("overbite", "Sobremordida / overbite (mm)", "numero", ayuda="Negativo = mordida abierta."),
        Campo("mordida_cruzada", "Mordida cruzada", "opcion",
              opciones=("No", "Anterior", "Posterior derecha", "Posterior izquierda", "Posterior bilateral")),
        Campo("mordida_abierta", "Mordida abierta", "opcion", opciones=("No", "Anterior", "Posterior")),
        Campo("apinamiento_sup", "Apiñamiento superior (mm)", "numero", ayuda="Discrepancia de espacio; negativo = espacios."),
        Campo("apinamiento_inf", "Apiñamiento inferior (mm)", "numero"),
        Campo("linea_media_sup", "Línea media superior", ayuda="Centrada, o desviada X mm a la derecha/izquierda."),
        Campo("linea_media_inf", "Línea media inferior"),
        Campo("curva_spee", "Curva de Spee", "opcion", opciones=("Plana", "Leve", "Profunda")),
        Campo("dientes_especiales", "Ausentes, incluidos o supernumerarios"),
    ]),
    Seccion("Funciones y hábitos", [
        Campo("respiracion", "Respiración", "opcion", opciones=("Nasal", "Bucal", "Mixta")),
        Campo("deglucion", "Deglución", "opcion", opciones=("Normal", "Atípica")),
        Campo("habitos", "Hábitos", VARIAS,
              opciones=("Succión digital", "Chupón o biberón", "Interposición lingual", "Onicofagia", "Bruxismo")),
        Campo("atm", "ATM", ayuda="Ruidos, dolor, desviación en apertura."),
    ]),
    Seccion("Cefalometría", [
        Campo("clase_esqueletica", "Clase esquelética", "opcion", opciones=("I", "II", "III")),
        Campo("patron_vertical", "Patrón vertical", "opcion",
              opciones=("Normodivergente", "Hipodivergente", "Hiperdivergente")),
        Campo("sna", "SNA (°)", "numero"),
        Campo("snb", "SNB (°)", "numero"),
        Campo("anb", "ANB (°)", "numero"),
        Campo("wits", "Wits (mm)", "numero"),
        Campo("fma", "FMA (°)", "numero"),
        Campo("sn_gome", "SN-GoMe (°)", "numero"),
        Campo("impa", "IMPA (°)", "numero"),
        Campo("u1_sn", "1-SN (°)", "numero"),
        Campo("cefalometria_otros", "Otros valores o análisis usado", "texto_largo"),
    ]),
    Seccion("Diagnóstico y plan", [
        Campo("diagnostico", "Diagnóstico ortodóntico", "texto_largo"),
        Campo("objetivos", "Objetivos del tratamiento", "texto_largo"),
        Campo("aparatologia", "Aparatología", "opcion",
              opciones=("Brackets metálicos", "Brackets estéticos", "Brackets de autoligado", "Alineadores",
                        "Aparatología removible", "Aparatología funcional", "Expansor / disyuntor",
                        "Ortopedia (máscara facial, mentonera)")),
        Campo("prescripcion", "Prescripción y slot", ayuda="p. ej. Roth 0.022, MBT 0.018."),
        Campo("extracciones", "Extracciones indicadas", ayuda="Dientes, o «sin extracciones»."),
        Campo("anclaje", "Anclaje", "opcion", opciones=("Mínimo", "Moderado", "Máximo", "Microtornillos")),
        Campo("duracion_meses", "Duración estimada (meses)", "numero"),
        Campo("retencion_plan", "Retención prevista"),
    ]),
]

ORTODONCIA_CONTROL = [
    Seccion("Aparatología", [
        Campo("arco_sup", "Arco superior", ayuda="Material y calibre, p. ej. NiTi 0.014, acero 0.019×0.025."),
        Campo("arco_inf", "Arco inferior"),
        Campo("cambio_arco", "Cambio de arco hoy", "opcion", opciones=("No", "Superior", "Inferior", "Ambos")),
        Campo("ligaduras", "Ligado", "opcion", opciones=("Elástico", "Metálico", "Autoligado", "No aplica")),
        Campo("cadenas_resortes", "Cadenas y resortes", ayuda="p. ej. cadeneta de 13 a 23, resorte abierto entre 14 y 16."),
        Campo("elasticos", "Elásticos intermaxilares", ayuda="Clase, tamaño, dientes y horas de uso."),
        Campo("brackets", "Brackets despegados o recementados", ayuda="Dientes."),
        Campo("alineador", "Alineador entregado (número)", "numero"),
        Campo("desgaste_interproximal", "Desgaste interproximal", ayuda="Dientes y mm."),
        Campo("otros_ajustes", "Otros ajustes", ayuda="Dobleces, microtornillos, activación del expansor…"),
    ]),
    Seccion("Evaluación", [
        Campo("higiene", "Higiene", "opcion", opciones=("Buena", "Regular", "Mala")),
        Campo("cooperacion", "Cooperación", "opcion", opciones=("Buena", "Regular", "Mala")),
        Campo("molestias", "Molestias o urgencias", ayuda="Llagas, alambre que pincha, dolor."),
        Campo("avance", "Avance observado", "texto_largo"),
        Campo("proximo_paso", "Próximo paso", "texto_largo"),
    ]),
    Seccion("Retención", [
        Campo("retenedor_sup", "Retenedor superior", "opcion",
              opciones=("No aplica", "Hawley", "Termoformado (tipo Essix)", "Fijo lingual")),
        Campo("retenedor_inf", "Retenedor inferior", "opcion",
              opciones=("No aplica", "Hawley", "Termoformado (tipo Essix)", "Fijo lingual")),
    ]),
]

# ------------------------------------------------------------------- cirugía

CIRUGIA = [
    Seccion("Procedimiento", [
        Campo("procedimiento", "Procedimiento", "opcion",
              opciones=("Exodoncia simple", "Exodoncia quirúrgica", "Tercer molar", "Resto radicular",
                        "Diente retenido (no tercer molar)", "Biopsia", "Frenectomía",
                        "Alveoloplastia / regularización ósea", "Drenaje de absceso", "Implante",
                        "Injerto óseo / regeneración", "Elevación de seno", "Cirugía periapical", "Otra")),
        Campo("dientes", "Dientes o zona", ayuda="Si es más de un diente, p. ej. 38 y 48."),
        Campo("indicacion", "Indicación", ayuda="Por qué se opera: caries no restaurable, pericoronitis, ortodoncia…"),
    ]),
    Seccion("Evaluación preoperatoria", [
        Campo("asa", "Riesgo ASA", "opcion", opciones=("ASA I", "ASA II", "ASA III", "ASA IV")),
        Campo("presion", "Presión arterial antes de operar", ayuda="p. ej. 120/80"),
        Campo("glicemia", "Glicemia (mg/dL)", "numero"),
        Campo("profilaxis", "Profilaxis antibiótica", ayuda="Medicamento, dosis y hora."),
        Campo("imagenes", "Imágenes evaluadas", VARIAS, opciones=("Periapical", "Panorámica", "Tomografía (CBCT)")),
        Campo("consentimiento", "Consentimiento informado firmado", SI_NO),
    ]),
    Seccion("Tercer molar o diente retenido", [
        Campo("pell_gregory_clase", "Pell y Gregory: clase (rama)", "opcion", opciones=("I", "II", "III")),
        Campo("pell_gregory_pos", "Pell y Gregory: posición (profundidad)", "opcion", opciones=("A", "B", "C")),
        Campo("winter", "Winter: angulación", "opcion",
              opciones=("Vertical", "Mesioangular", "Distoangular", "Horizontal", "Vestibuloversión",
                        "Linguoversión", "Invertido")),
        Campo("relacion_anatomica", "Relación con conducto dentario o seno maxilar"),
    ]),
    Seccion("Anestesia", [
        Campo("tecnica_anestesia", "Técnica", VARIAS,
              opciones=("Infiltrativa", "Troncular del dentario inferior", "Mentoniana", "Infraorbitaria",
                        "Tuberositaria (alveolar superior posterior)", "Nasopalatina", "Palatina anterior",
                        "Intraligamentaria")),
        Campo("anestesico", "Anestésico", "opcion",
              opciones=("Lidocaína 2 % con epinefrina 1:80.000", "Lidocaína 2 % con epinefrina 1:100.000",
                        "Articaína 4 % con epinefrina 1:100.000", "Articaína 4 % con epinefrina 1:200.000",
                        "Mepivacaína 3 % sin vasoconstrictor", "Mepivacaína 2 % con epinefrina",
                        "Prilocaína 3 % con felipresina", "Otro")),
        Campo("cartuchos", "Cartuchos", "numero"),
    ]),
    Seccion("Técnica quirúrgica", [
        Campo("colgajo", "Colgajo", "opcion",
              opciones=("Sin colgajo", "Envolvente", "Triangular", "Trapezoidal", "Otro")),
        Campo("pasos", "Se hizo", VARIAS,
              opciones=("Ostectomía", "Odontosección", "Curetaje del alvéolo", "Regularización ósea",
                        "Irrigación con suero", "Toma de biopsia")),
        Campo("hemostasia", "Hemostasia", VARIAS,
              opciones=("Compresión", "Esponja de gelatina o colágeno", "Celulosa oxidada", "Ácido tranexámico",
                        "Electrocauterio", "Sutura")),
        Campo("injerto", "Injerto, membrana o PRF", ayuda="Tipo, marca y cantidad."),
        Campo("sutura", "Sutura", "opcion",
              opciones=("Sin sutura", "Seda 3-0", "Seda 4-0", "Reabsorbible 3-0", "Reabsorbible 4-0", "Nylon 5-0",
                        "PTFE", "Otra")),
        Campo("puntos", "Puntos", "numero"),
        Campo("duracion_min", "Duración (minutos)", "numero"),
        Campo("descripcion", "Descripción del procedimiento", "texto_largo"),
    ]),
    Seccion("Implante", [
        Campo("implante_sistema", "Marca y sistema"),
        Campo("implante_diametro", "Diámetro (mm)", "numero"),
        Campo("implante_longitud", "Longitud (mm)", "numero"),
        Campo("implante_lote", "Lote"),
        Campo("torque", "Torque de inserción (Ncm)", "numero"),
        Campo("isq", "Estabilidad (ISQ)"),
        Campo("carga", "Carga", "opcion", opciones=("Inmediata", "Temprana", "Diferida")),
        Campo("cierre", "Cierre", "opcion",
              opciones=("Tornillo de cierre (sumergido)", "Pilar de cicatrización", "Provisional inmediato")),
    ]),
    Seccion("Complicaciones y postoperatorio", [
        Campo("complicaciones", "Complicaciones", VARIAS,
              opciones=("Sangrado aumentado", "Fractura radicular", "Fractura de tabla ósea",
                        "Comunicación oroantral", "Lesión de nervio / parestesia", "Desplazamiento de diente o fragmento",
                        "Lesión de tejidos blandos")),
        Campo("biopsia", "Muestra enviada a biopsia", SI_NO, ayuda="En el detalle: laboratorio y descripción."),
        Campo("receta", "Medicación indicada", "texto_largo"),
        Campo("indicaciones_entregadas", "Indicaciones postoperatorias", "opcion",
              opciones=("Escritas y verbales", "Verbales", "Escritas")),
        Campo("retiro_sutura", "Retiro de sutura", "fecha"),
    ]),
]

# ------------------------------------------------------------ rehabilitación

KENNEDY = ("Clase I", "Clase II", "Clase III", "Clase IV", "Desdentado total", "No aplica")

REHABILITACION = [
    Seccion("Trabajo", [
        Campo("tipo_trabajo", "Tipo de trabajo", "opcion",
              opciones=("Corona unitaria", "Puente fijo", "Incrustación (inlay / onlay / overlay)", "Carilla",
                        "Perno / muñón", "Prótesis sobre implante", "Prótesis parcial removible", "Prótesis total",
                        "Prótesis inmediata", "Placa oclusal", "Provisional", "Otro")),
        Campo("dientes", "Dientes", ayuda="p. ej. 14 a 16 (puente: pilares 14 y 16, póntico 15)."),
        Campo("etapa", "Etapa de esta sesión", "opcion",
              opciones=("Diagnóstico / encerado", "Preparación", "Provisional", "Impresión o escaneo",
                        "Prueba de estructura o metal", "Prueba de bizcocho / estética", "Registro intermaxilar",
                        "Prueba de dientes en cera", "Cementación o instalación", "Control y ajuste",
                        "Reparación o rebase")),
        Campo("material", "Material", "opcion",
              opciones=("Zirconio", "Disilicato de litio", "Metal-porcelana", "Resina / composite CAD-CAM",
                        "PMMA (provisional)", "Acrílico", "Metal-acrílico (esquelético)", "Flexible (termoplástico)",
                        "Otro")),
    ]),
    Seccion("Preparación e impresión", [
        Campo("terminacion", "Línea de terminación", "opcion",
              opciones=("Chamfer", "Hombro", "Hombro biselado", "Filo de cuchillo / vertical")),
        Campo("retraccion", "Retracción gingival", ayuda="Hilo (número) o pasta."),
        Campo("impresion", "Impresión", "opcion",
              opciones=("Silicona por adición", "Silicona por condensación", "Poliéter", "Alginato",
                        "Escaneo intraoral")),
        Campo("tecnica_impresion", "Técnica", "opcion", opciones=("Un paso", "Dos pasos", "Cubeta individual")),
        Campo("registro", "Registro de mordida", ayuda="Material y posición (MIC, relación céntrica)."),
        Campo("dvo", "Dimensión vertical"),
        Campo("arco_facial", "Arco facial", SI_NO),
    ]),
    Seccion("Color", [
        Campo("guia_color", "Guía", "opcion", opciones=("VITA Classical", "VITA 3D-Master", "Otra")),
        Campo("color", "Color", ayuda="p. ej. A2 cervical, A1 incisal."),
        Campo("caracterizacion", "Caracterización", ayuda="Translucidez, manchas, mamelones…"),
    ]),
    Seccion("Prótesis removible", [
        Campo("kennedy_sup", "Kennedy superior", "opcion", opciones=KENNEDY),
        Campo("kennedy_inf", "Kennedy inferior", "opcion", opciones=KENNEDY),
        Campo("soporte", "Soporte", "opcion",
              opciones=("Dentosoportada", "Mucosoportada", "Dentomucosoportada", "Implantosoportada")),
        Campo("retenedores", "Retenedores y conectores"),
    ]),
    Seccion("Sobre implantes", [
        Campo("plataforma", "Plataforma / conexión"),
        Campo("pilar", "Pilar", ayuda="Tipo y altura."),
        Campo("retencion_implante", "Retención", "opcion", opciones=("Atornillada", "Cementada")),
        Campo("torque_pilar", "Torque del tornillo (Ncm)", "numero"),
    ]),
    Seccion("Cementación o instalación", [
        Campo("cemento", "Cemento", "opcion",
              opciones=("Resinoso dual con adhesivo", "Resinoso autoadhesivo", "Ionómero de vidrio",
                        "Ionómero modificado con resina", "Fosfato de zinc", "Provisional")),
        Campo("tratamiento_superficie", "Tratamiento de superficies", ayuda="Grabado, silano, arenado, adhesivo."),
        Campo("verificado", "Verificado", VARIAS,
              opciones=("Ajuste marginal", "Contactos proximales", "Oclusión", "Rx de control")),
    ]),
    Seccion("Laboratorio", [
        Campo("laboratorio", "Laboratorio"),
        Campo("envio", "Enviado el", "fecha"),
        Campo("entrega", "Entrega prevista", "fecha"),
        Campo("indicaciones", "Indicaciones al paciente", "texto_largo"),
    ]),
]

# ------------------------------------------------------------------- tipos


@dataclass(frozen=True)
class TipoAnexo:
    clave: str
    nombre: str
    especialidad: str
    secciones: list
    diente: str = "no"  # "obligatorio", "opcional" o "no"
    conductos: bool = False
    periodontograma: bool = False
    descripcion: str = ""
    extra: dict = field(default_factory=dict)


ESPECIALIDADES = [
    ("endodoncia", "Endodoncia"),
    ("periodoncia", "Periodoncia"),
    ("ortodoncia", "Ortodoncia"),
    ("cirugia", "Cirugía"),
    ("rehabilitacion", "Rehabilitación"),
]

TIPOS = [
    TipoAnexo(
        "endodoncia", "Endodoncia", "endodoncia", ENDODONCIA, diente="obligatorio", conductos=True,
        descripcion="Dolor, examen, pruebas de sensibilidad, Rx, diagnóstico AAE, conductos y longitudes de trabajo.",
    ),
    TipoAnexo(
        "periodoncia", "Periodontograma", "periodoncia", PERIODONCIA, periodontograma=True,
        descripcion="Sondaje, margen gingival, nivel de inserción, sangrado, placa, movilidad y furcas; "
                    "diagnóstico AAP/EFP 2017.",
    ),
    TipoAnexo(
        "ortodoncia_inicio", "Ortodoncia: diagnóstico", "ortodoncia", ORTODONCIA_INICIO,
        descripcion="Análisis facial y oclusal, hábitos, cefalometría y plan.",
    ),
    TipoAnexo(
        "ortodoncia_control", "Ortodoncia: control", "ortodoncia", ORTODONCIA_CONTROL,
        descripcion="Arcos, elásticos y ajustes de cada visita.",
    ),
    TipoAnexo(
        "cirugia", "Cirugía", "cirugia", CIRUGIA, diente="opcional",
        descripcion="Preoperatorio, anestesia, técnica, implante, complicaciones y postoperatorio.",
    ),
    TipoAnexo(
        "rehabilitacion", "Rehabilitación", "rehabilitacion", REHABILITACION, diente="opcional",
        descripcion="Coronas, puentes, carillas y prótesis: etapa, materiales, impresión, color y cementación.",
    ),
]

TIPOS_POR_CLAVE = {t.clave: t for t in TIPOS}

# Qué se muestra en la columna «Resumen» de la lista de anexos (si están vacíos, lo primero anotado).
RESUMEN = {
    "endodoncia": ("dx_pulpar", "dx_periapical", "tratamiento", "sesion"),
    "periodoncia": ("diagnostico_texto", "condicion", "momento"),
    "ortodoncia_inicio": ("aparatologia", "diagnostico"),
    "ortodoncia_control": ("arco_sup", "arco_inf", "avance"),
    "cirugia": ("procedimiento", "dientes", "indicacion"),
    "rehabilitacion": ("tipo_trabajo", "dientes", "etapa", "material"),
}
CHOICES = [(t.clave, t.nombre) for t in TIPOS]


def tipo(clave):
    return TIPOS_POR_CLAVE[clave]
