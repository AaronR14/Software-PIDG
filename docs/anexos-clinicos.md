# Anexos clínicos por especialidad

Los **anexos** son parte de la ficha del paciente y guardan los datos propios de cada especialidad:
endodoncia, periodontograma, ortodoncia (diagnóstico y control), cirugía y rehabilitación. Solo los ven
y llenan los odontólogos; recepción recibe 403, igual que el resto de la ficha.

## Cómo se usan

- **Se llenan desde la ficha**, en la pestaña **Anexos** («Nuevo anexo»). Cada anexo tiene su fecha y,
  si aplica, su diente. La evolución no sirve para crear anexos.
- **Un solo ítem por anexo:** hay un anexo por tipo (y por diente cuando aplica, p. ej. endodoncia del
  26). La lista muestra solo ese ítem con su estado actual. «Actualizar» abre el formulario con todo lo
  anotado (incluido el periodontograma completo); se cambia lo necesario y se guarda. Por registro
  clínico nada se pisa: cada actualización queda como versión en el «Historial de cambios» dentro del
  anexo. Un error se anula con motivo y vuelve a valer la versión anterior.
- **En cada evolución se corrobora** que los anexos vigentes del paciente siguen al día: aparece
  «Anexos de la ficha» con una casilla por anexo y no se puede guardar la evolución sin marcarlas. Si algo
  cambió, «Actualizar» abre el anexo en otra pestaña; un anexo actualizado ese mismo día cuenta como
  revisado. La evolución muestra luego qué anexos se corroboraron y cada anexo dice en cuántas sesiones
  se corroboró.
- El primer periodontograma toma del odontograma qué dientes están ausentes o son implantes.
- Botón **Imprimir** en cada anexo.

## Periodontograma

Por diente: estado (presente, ausente, implante: clic en el número), movilidad (0-3), pronóstico individual (Kwok y Caton: favorable, cuestionable, desfavorable, sin esperanza) y furcas (0-3; molares
superiores V, M y D por palatino, molares inferiores V y L, 14 y 24 M y D). Por sitio (3 por vestibular y 3
por palatino/lingual): profundidad de sondaje (PS), margen gingival (MG), sangrado, placa y supuración.

- **MG** = distancia del límite amelocementario al margen: **positivo si hay recesión**, negativo si el
  margen está por encima (agrandamiento). **NIC = PS + MG** se calcula solo.
- Al escribir un dígito el cursor salta al sitio siguiente (se desactiva para medidas de 10 mm o más).
- El gráfico dibuja cada diente (corona y raíces, vista vestibular y palatina/lingual; los implantes como implante) y encima el margen (rojo) y el fondo de la bolsa (azul) desde la línea amelocementaria, en escala de mm. Los dibujos son siluetas propias con medidas promedio.
- Resumen: % de sangrado al sondaje, % de placa, sondaje y NIC medios, sitios PS 4-5 y ≥ 6 mm, NIC
  interproximal máximo con el **estadio orientativo** (AAP/EFP 2017) y la extensión (< 30 % localizada),
  dientes con movilidad y furcas. Si hay uno anterior, compara con él.

## Cómo cambiar los campos

En `apps/clinica/campos_anexos.py`, igual que la ficha (`campos_ficha.py`): se cambian etiquetas y
opciones sin migraciones, nunca la `clave`. Hay un tipo extra, `"varias"` (casillas). Un tipo de anexo
nuevo se agrega a la lista `TIPOS`.

**Endodoncia:** el diagnóstico usa la terminología de la AAE (consenso 2009, publicada en 2013), que es
la vigente. La AAE y la ESE publicaron en 2025 una propuesta de actualización (pulpa clínicamente normal,
pulpitis leve / severa, periodontitis apical localizada, etc.) que aún no es oficial; si se adopta, basta
cambiar `DX_PULPAR_AAE` y `DX_PERIAPICAL_AAE`.

## Campos de cada anexo

### Endodoncia

Diente: obligatorio.

**Motivo y dolor**

- Motivo de consulta o referencia _(texto largo)_
- Dolor _(Sí/No + detalle)_
- Tiempo de evolución _(texto)_
- Aparición _(una opción)_: Provocado · Espontáneo · Espontáneo y provocado
- Intensidad (0 a 10) _(número)_
- Carácter _(una opción)_: Agudo / punzante · Sordo · Pulsátil · Irradiado
- Duración tras el estímulo _(una opción)_: Cede al retirar el estímulo · Persiste segundos · Persiste minutos u horas · Continuo
- Localización _(una opción)_: Localizado · Difuso · Referido
- Lo provoca o aumenta _(varias opciones)_: Frío · Calor · Dulce · Masticar / morder · Al acostarse · Al agacharse
- Lo despierta de noche _(Sí/No + detalle)_
- Qué lo alivia _(texto)_

**Examen clínico del diente**

- Caries _(una opción)_: No · Superficial · Media · Profunda · Con exposición pulpar
- Restauración presente _(texto)_
- Fractura o fisura _(una opción)_: No · Fisura (diente fisurado) · Fractura coronaria sin exposición pulpar · Fractura coronaria con exposición pulpar · Fractura corono-radicular · Fractura radicular vertical
- Cambio de color de la corona _(Sí/No + detalle)_
- Tumefacción _(una opción)_: No · Intraoral localizada · Extraoral / difusa (celulitis)
- Fístula (tracto sinusal) _(Sí/No + detalle)_
- Movilidad _(una opción)_: 0 · 1 · 2 · 3
- Sondaje periodontal máximo (mm) _(número)_
- Tratamiento endodóntico previo _(una opción)_: No · Iniciado (acceso o pulpectomía) · Endodoncia terminada

**Pruebas de sensibilidad y periapicales**

- Prueba al frío _(una opción)_: Normal (responde y cede al retirar el estímulo) · Exagerada que cede rápido · Exagerada y persistente (más de 10 s) · Retardada · Sin respuesta · No realizada
- Prueba al calor _(una opción)_: Normal (responde y cede al retirar el estímulo) · Exagerada que cede rápido · Exagerada y persistente (más de 10 s) · Retardada · Sin respuesta · No realizada
- Prueba eléctrica _(texto)_
- Percusión vertical _(una opción)_: Negativa · Positiva leve · Positiva · No realizada
- Percusión horizontal _(una opción)_: Negativa · Positiva leve · Positiva · No realizada
- Palpación apical _(una opción)_: Normal · Sensible · Con tumefacción · No realizada
- Prueba de mordida _(una opción)_: Negativa · Dolor al morder · Dolor al soltar (sugiere fisura) · No realizada
- Diente control _(texto)_

**Hallazgos radiográficos**

- Imágenes _(varias opciones)_: Periapical · Aleta de mordida · Panorámica · Tomografía (CBCT)
- Cámara pulpar _(una opción)_: Normal · Estrecha / calcificada · Nódulos pulpares · Comunicada con caries
- Raíces y conductos _(texto)_
- Espacio del ligamento periodontal _(una opción)_: Normal · Ensanchado
- Lámina dura _(una opción)_: Intacta · Interrumpida
- Lesión periapical _(una opción)_: No · Radiolúcida · Radiopaca (osteítis condensante) · Mixta
- Tamaño de la lesión (mm) _(texto)_
- Reabsorción _(una opción)_: No · Interna · Externa · Cervical invasiva · Apical
- Otros hallazgos _(texto largo)_

**Diagnóstico (terminología AAE)**

- Diagnóstico pulpar _(una opción)_: Pulpa normal · Pulpitis reversible · Pulpitis irreversible sintomática · Pulpitis irreversible asintomática · Necrosis pulpar · Previamente tratado · Terapia previamente iniciada
- Diagnóstico periapical _(una opción)_: Tejidos apicales normales · Periodontitis apical sintomática · Periodontitis apical asintomática · Absceso apical agudo · Absceso apical crónico · Osteítis condensante
- Diagnóstico complementario _(texto)_
- Pronóstico _(una opción)_: Favorable · Reservado · Desfavorable

**Tratamiento de esta sesión**

- Tratamiento _(una opción)_: Recubrimiento pulpar indirecto · Recubrimiento pulpar directo · Pulpotomía parcial · Pulpotomía · Tratamiento de conductos (pulpectomía) · Tratamiento de conductos (necropulpectomía) · Retratamiento · Apexificación · Endodoncia regenerativa · Cirugía apical · Urgencia (apertura / drenaje) · Referido a otro especialista
- Sesión _(una opción)_: Única · Primera · Intermedia · Final (obturación)
- Anestesia _(texto)_
- Aislamiento _(una opción)_: Absoluto (dique de goma) · Relativo
- Se hizo _(varias opciones)_: Acceso · Localización de conductos · Permeabilización · Conductometría · Instrumentación · Medicación intraconducto · Obturación · Restauración provisional · Drenaje
- Instrumentación _(una opción)_: Manual · Rotatoria · Reciprocante · Mixta
- Sistema de limas _(texto)_
- Irrigación _(varias opciones)_: Hipoclorito de sodio · EDTA 17 % · Clorhexidina 2 % · Suero fisiológico
- Concentración del hipoclorito (%) _(número)_
- Activación del irrigante _(una opción)_: Ninguna · Ultrasónica · Sónica · Manual dinámica
- Medicación intraconducto _(una opción)_: Ninguna · Hidróxido de calcio · Otra
- Técnica de obturación _(una opción)_: Condensación lateral · Cono único · Onda continua / termoplastificada · Gutapercha con portador · Otra
- Cemento sellador _(una opción)_: Resina epóxica (tipo AH Plus) · Biocerámico · Óxido de zinc-eugenol · Hidróxido de calcio · Otro
- Obturación en la Rx _(una opción)_: Adecuada · Corta (más de 2 mm del ápice) · Sobreextendida · Con espacios
- Restauración provisional _(una opción)_: Ionómero de vidrio · Provisional tipo Cavit · Resina · Otra
- Complicaciones _(varias opciones)_: Instrumento separado · Perforación · Escalón / transporte · Conducto no negociable · Extrusión de hipoclorito · Enfisema · Sobreobturación
- Restauración definitiva indicada _(una opción)_: Resina · Incrustación / onlay · Corona · Perno y corona · Por definir
- Indicaciones y medicación _(texto largo)_

**Conductos y longitudes de trabajo** (tabla, una fila por conducto)

- Conducto · Referencia · Long. aparente (mm) · Long. de trabajo (mm) · Método · Lima apical inicial · Lima apical maestra · Cono maestro

### Periodontograma

**Periodontograma** (ver arriba).

**Registro**

- Momento _(una opción)_: Examen inicial · Reevaluación · Mantenimiento periodontal
- Fenotipo gingival _(una opción)_: Fino · Grueso
- Factores de riesgo y locales _(varias opciones)_: Tabaquismo · Diabetes · Placa / higiene deficiente · Cálculo · Restauraciones desajustadas · Apiñamiento · Trauma oclusal / bruxismo · Estrés
- Pérdida ósea radiográfica _(texto largo)_
- Dientes perdidos por periodontitis _(número)_

**Diagnóstico (clasificación AAP/EFP 2017)**

- Condición _(una opción)_: Salud periodontal · Gingivitis inducida por placa · Enfermedad gingival no inducida por placa · Periodontitis · Enfermedad periodontal necrosante · Periodontitis como manifestación de enfermedad sistémica · Absceso periodontal · Lesión endoperiodontal · Condición mucogingival / recesiones
- Estadio _(una opción)_: I (NIC 1-2 mm) · II (NIC 3-4 mm) · III (NIC ≥ 5 mm, hasta 4 dientes perdidos) · IV (NIC ≥ 5 mm, 5 o más dientes perdidos o rehabilitación compleja)
- Extensión _(una opción)_: Localizada (menos del 30 % de los dientes) · Generalizada (30 % o más) · Patrón molar-incisivo
- Grado _(una opción)_: A (progresión lenta) · B (progresión moderada) · C (progresión rápida)
- Diagnóstico escrito _(texto largo)_
- Pronóstico general _(una opción)_: Bueno · Reservado · Malo

**Tratamiento**

- Paso de tratamiento _(una opción)_: Paso 1: control de placa y factores de riesgo · Paso 2: raspado y alisado radicular · Paso 3: cirugía periodontal · Paso 4: mantenimiento
- Zona tratada _(varias opciones)_: Cuadrante 1 · Cuadrante 2 · Cuadrante 3 · Cuadrante 4 · Boca completa
- Procedimiento _(texto largo)_
- Anestesia _(texto)_
- Coadyuvantes _(texto)_
- Instrucciones de higiene _(texto)_
- Próxima reevaluación o mantenimiento _(texto)_

### Ortodoncia: diagnóstico

**Análisis facial**

- Patrón facial _(una opción)_: Mesofacial · Dolicofacial · Braquifacial
- Perfil _(una opción)_: Recto · Convexo · Cóncavo
- Simetría _(una opción)_: Simétrico · Asimétrico
- Sonrisa _(una opción)_: Normal · Gingival · Baja (poca exposición)
- Competencia labial _(una opción)_: Competente · Incompetente

**Análisis dental y oclusal**

- Dentición _(una opción)_: Primaria · Mixta · Permanente
- Clase molar derecha _(una opción)_: I · II · III · No registrable
- Clase molar izquierda _(una opción)_: I · II · III · No registrable
- Clase canina derecha _(una opción)_: I · II · III · No registrable
- Clase canina izquierda _(una opción)_: I · II · III · No registrable
- Resalte / overjet (mm) _(número)_
- Sobremordida / overbite (mm) _(número)_
- Mordida cruzada _(una opción)_: No · Anterior · Posterior derecha · Posterior izquierda · Posterior bilateral
- Mordida abierta _(una opción)_: No · Anterior · Posterior
- Apiñamiento superior (mm) _(número)_
- Apiñamiento inferior (mm) _(número)_
- Línea media superior _(texto)_
- Línea media inferior _(texto)_
- Curva de Spee _(una opción)_: Plana · Leve · Profunda
- Ausentes, incluidos o supernumerarios _(texto)_

**Funciones y hábitos**

- Respiración _(una opción)_: Nasal · Bucal · Mixta
- Deglución _(una opción)_: Normal · Atípica
- Hábitos _(varias opciones)_: Succión digital · Chupón o biberón · Interposición lingual · Onicofagia · Bruxismo
- ATM _(texto)_

**Cefalometría**

- Clase esquelética _(una opción)_: I · II · III
- Patrón vertical _(una opción)_: Normodivergente · Hipodivergente · Hiperdivergente
- SNA (°) _(número)_
- SNB (°) _(número)_
- ANB (°) _(número)_
- Wits (mm) _(número)_
- FMA (°) _(número)_
- SN-GoMe (°) _(número)_
- IMPA (°) _(número)_
- 1-SN (°) _(número)_
- Otros valores o análisis usado _(texto largo)_

**Diagnóstico y plan**

- Diagnóstico ortodóntico _(texto largo)_
- Objetivos del tratamiento _(texto largo)_
- Aparatología _(una opción)_: Brackets metálicos · Brackets estéticos · Brackets de autoligado · Alineadores · Aparatología removible · Aparatología funcional · Expansor / disyuntor · Ortopedia (máscara facial, mentonera)
- Prescripción y slot _(texto)_
- Extracciones indicadas _(texto)_
- Anclaje _(una opción)_: Mínimo · Moderado · Máximo · Microtornillos
- Duración estimada (meses) _(número)_
- Retención prevista _(texto)_

### Ortodoncia: control

**Aparatología**

- Arco superior _(texto)_
- Arco inferior _(texto)_
- Cambio de arco hoy _(una opción)_: No · Superior · Inferior · Ambos
- Ligado _(una opción)_: Elástico · Metálico · Autoligado · No aplica
- Cadenas y resortes _(texto)_
- Elásticos intermaxilares _(texto)_
- Brackets despegados o recementados _(texto)_
- Alineador entregado (número) _(número)_
- Desgaste interproximal _(texto)_
- Otros ajustes _(texto)_

**Evaluación**

- Higiene _(una opción)_: Buena · Regular · Mala
- Cooperación _(una opción)_: Buena · Regular · Mala
- Molestias o urgencias _(texto)_
- Avance observado _(texto largo)_
- Próximo paso _(texto largo)_

**Retención**

- Retenedor superior _(una opción)_: No aplica · Hawley · Termoformado (tipo Essix) · Fijo lingual
- Retenedor inferior _(una opción)_: No aplica · Hawley · Termoformado (tipo Essix) · Fijo lingual

### Cirugía

Diente: opcional.

**Procedimiento**

- Procedimiento _(una opción)_: Exodoncia simple · Exodoncia quirúrgica · Tercer molar · Resto radicular · Diente retenido (no tercer molar) · Biopsia · Frenectomía · Alveoloplastia / regularización ósea · Drenaje de absceso · Implante · Injerto óseo / regeneración · Elevación de seno · Cirugía periapical · Otra
- Dientes o zona _(texto)_
- Indicación _(texto)_

**Evaluación preoperatoria**

- Riesgo ASA _(una opción)_: ASA I · ASA II · ASA III · ASA IV
- Presión arterial antes de operar _(texto)_
- Glicemia (mg/dL) _(número)_
- Profilaxis antibiótica _(texto)_
- Imágenes evaluadas _(varias opciones)_: Periapical · Panorámica · Tomografía (CBCT)
- Consentimiento informado firmado _(Sí/No + detalle)_

**Tercer molar o diente retenido**

- Pell y Gregory: clase (rama) _(una opción)_: I · II · III
- Pell y Gregory: posición (profundidad) _(una opción)_: A · B · C
- Winter: angulación _(una opción)_: Vertical · Mesioangular · Distoangular · Horizontal · Vestibuloversión · Linguoversión · Invertido
- Relación con conducto dentario o seno maxilar _(texto)_

**Anestesia**

- Técnica _(varias opciones)_: Infiltrativa · Troncular del dentario inferior · Mentoniana · Infraorbitaria · Tuberositaria (alveolar superior posterior) · Nasopalatina · Palatina anterior · Intraligamentaria
- Anestésico _(una opción)_: Lidocaína 2 % con epinefrina 1:80.000 · Lidocaína 2 % con epinefrina 1:100.000 · Articaína 4 % con epinefrina 1:100.000 · Articaína 4 % con epinefrina 1:200.000 · Mepivacaína 3 % sin vasoconstrictor · Mepivacaína 2 % con epinefrina · Prilocaína 3 % con felipresina · Otro
- Cartuchos _(número)_

**Técnica quirúrgica**

- Colgajo _(una opción)_: Sin colgajo · Envolvente · Triangular · Trapezoidal · Otro
- Se hizo _(varias opciones)_: Ostectomía · Odontosección · Curetaje del alvéolo · Regularización ósea · Irrigación con suero · Toma de biopsia
- Hemostasia _(varias opciones)_: Compresión · Esponja de gelatina o colágeno · Celulosa oxidada · Ácido tranexámico · Electrocauterio · Sutura
- Injerto, membrana o PRF _(texto)_
- Sutura _(una opción)_: Sin sutura · Seda 3-0 · Seda 4-0 · Reabsorbible 3-0 · Reabsorbible 4-0 · Nylon 5-0 · PTFE · Otra
- Puntos _(número)_
- Duración (minutos) _(número)_
- Descripción del procedimiento _(texto largo)_

**Implante**

- Marca y sistema _(texto)_
- Diámetro (mm) _(número)_
- Longitud (mm) _(número)_
- Lote _(texto)_
- Torque de inserción (Ncm) _(número)_
- Estabilidad (ISQ) _(texto)_
- Carga _(una opción)_: Inmediata · Temprana · Diferida
- Cierre _(una opción)_: Tornillo de cierre (sumergido) · Pilar de cicatrización · Provisional inmediato

**Complicaciones y postoperatorio**

- Complicaciones _(varias opciones)_: Sangrado aumentado · Fractura radicular · Fractura de tabla ósea · Comunicación oroantral · Lesión de nervio / parestesia · Desplazamiento de diente o fragmento · Lesión de tejidos blandos
- Muestra enviada a biopsia _(Sí/No + detalle)_
- Medicación indicada _(texto largo)_
- Indicaciones postoperatorias _(una opción)_: Escritas y verbales · Verbales · Escritas
- Retiro de sutura _(fecha)_

### Rehabilitación

Diente: opcional.

**Trabajo**

- Tipo de trabajo _(una opción)_: Corona unitaria · Puente fijo · Incrustación (inlay / onlay / overlay) · Carilla · Perno / muñón · Prótesis sobre implante · Prótesis parcial removible · Prótesis total · Prótesis inmediata · Placa oclusal · Provisional · Otro
- Dientes _(texto)_
- Etapa de esta sesión _(una opción)_: Diagnóstico / encerado · Preparación · Provisional · Impresión o escaneo · Prueba de estructura o metal · Prueba de bizcocho / estética · Registro intermaxilar · Prueba de dientes en cera · Cementación o instalación · Control y ajuste · Reparación o rebase
- Material _(una opción)_: Zirconio · Disilicato de litio · Metal-porcelana · Resina / composite CAD-CAM · PMMA (provisional) · Acrílico · Metal-acrílico (esquelético) · Flexible (termoplástico) · Otro

**Preparación e impresión**

- Línea de terminación _(una opción)_: Chamfer · Hombro · Hombro biselado · Filo de cuchillo / vertical
- Retracción gingival _(texto)_
- Impresión _(una opción)_: Silicona por adición · Silicona por condensación · Poliéter · Alginato · Escaneo intraoral
- Técnica _(una opción)_: Un paso · Dos pasos · Cubeta individual
- Registro de mordida _(texto)_
- Dimensión vertical _(texto)_
- Arco facial _(Sí/No + detalle)_

**Color**

- Guía _(una opción)_: VITA Classical · VITA 3D-Master · Otra
- Color _(texto)_
- Caracterización _(texto)_

**Prótesis removible**

- Kennedy superior _(una opción)_: Clase I · Clase II · Clase III · Clase IV · Desdentado total · No aplica
- Kennedy inferior _(una opción)_: Clase I · Clase II · Clase III · Clase IV · Desdentado total · No aplica
- Soporte _(una opción)_: Dentosoportada · Mucosoportada · Dentomucosoportada · Implantosoportada
- Retenedores y conectores _(texto)_

**Sobre implantes**

- Plataforma / conexión _(texto)_
- Pilar _(texto)_
- Retención _(una opción)_: Atornillada · Cementada
- Torque del tornillo (Ncm) _(número)_

**Cementación o instalación**

- Cemento _(una opción)_: Resinoso dual con adhesivo · Resinoso autoadhesivo · Ionómero de vidrio · Ionómero modificado con resina · Fosfato de zinc · Provisional
- Tratamiento de superficies _(texto)_
- Verificado _(varias opciones)_: Ajuste marginal · Contactos proximales · Oclusión · Rx de control

**Laboratorio**

- Laboratorio _(texto)_
- Enviado el _(fecha)_
- Entrega prevista _(fecha)_
- Indicaciones al paciente _(texto largo)_

