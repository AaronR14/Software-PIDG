# Ficha clínica

Solo la ven los odontólogos. Recepción recibe "acceso denegado" en todas sus pantallas, y cada apertura
queda en el registro de accesos (quién, cuándo, desde qué IP).

| Pestaña | Qué hay | Cómo se corrige un error |
| --- | --- | --- |
| Resumen y antecedentes | Motivo de consulta, antecedentes médicos, alergias, medicamentos, hábitos, antecedentes odontológicos. Miniatura del odontograma, último examen y últimas evoluciones | Se guarda una versión nueva; todas las anteriores quedan en "Historial" |
| Examen clínico | Signos vitales, examen extraoral e intraoral, oclusión, diagnóstico y plan sugerido. Uno por fecha (inicial, controles) | Se anula con motivo |
| Odontograma | FDI permanente, temporal o mixto; marcas por diente y por cara; versiones por día | Se anula con motivo |
| Evoluciones | Lo que se hizo en cada sesión, con la cita si la hubo | Se anula con motivo |
| Anexos | Endodoncia, periodontograma, ortodoncia, cirugía y rehabilitación, con fecha y versiones; en cada evolución se corrobora que siguen al día (ver `docs/anexos-clinicos.md`) | Versión nueva al actualizar; se anula con motivo |
| Rx y archivos | Radiografías, fotos y documentos (imágenes, PDF, DICOM; 20 MB máx.) | Se anula con motivo |

Arriba de todas las pestañas sale una **alerta médica** en rojo con los datos marcados como alerta
(alergias, anticoagulantes, embarazo, cardiopatía, etc.). También la ve el odontólogo en el detalle del paciente.

## Supuestos (por confirmar con la ficha en papel del consultorio)

- **Los campos son los habituales de una historia odontológica**, no los del consultorio: todavía no tenemos
  su ficha en papel. Están en un solo archivo, [`apps/clinica/campos_ficha.py`](../apps/clinica/campos_ficha.py),
  y se cambian sin tocar la base de datos (ver abajo).
- Qué datos disparan la alerta médica: alergias, reacción a la anestesia, hipertensión, cardiopatía, diabetes,
  coagulación, anticoagulantes, epilepsia, cáncer o radioterapia, bifosfonatos y embarazo.
- Hallazgos del odontograma: los odontólogos los agregan, cambian o desactivan en la pantalla
  "Hallazgos del odontograma" (enlace en Precios y en el odontograma). Un hallazgo ya usado no se renombra
  ni se borra: se desactiva y se crea otro. Colores: rojo = por tratar,
  azul = realizado en el consultorio, verde = tratamiento previo de otro lugar.
- **Dentición según la edad** (sale de la fecha de nacimiento): primaria (51–85) hasta los 5 años, mixta
  (primarios + permanentes juntos) de 6 a 12, permanente desde los 13. Sin fecha de nacimiento se muestra la
  permanente y se avisa. El odontólogo puede fijarla a mano en el odontograma y volver a "automática".
- El odontograma se dibuja visto de frente: el lado derecho del paciente queda a la izquierda de la pantalla.
- El examen nuevo arranca con los valores del último examen, para cambiar solo lo distinto.
- Los archivos se guardan en el disco del servidor y solo se entregan a un odontólogo con sesión iniciada
  (nunca hay enlace público).
- Marcar ítems del plan como realizados desde la evolución queda para el módulo de planes y presupuestos.

## Cómo ajustar los campos

Todo está en `apps/clinica/campos_ficha.py`; no hace falta crear migraciones.

- **Agregar** un campo: añade `Campo("clave", "Etiqueta", "tipo")` en su sección.
- **Quitar** un campo: bórralo de la lista. Lo ya guardado no se pierde, solo deja de mostrarse.
- **Cambiar el texto** que se ve: cambia la etiqueta, nunca la clave.
- Tipos: `texto`, `texto_largo`, `si_no` (con detalle), `opcion` (con `opciones=(...)`), `numero`, `fecha`.
- `alerta=True` lo muestra en la alerta médica.

## Datos

Antecedentes y examen guardan sus campos en una columna JSON (`datos`). Los antecedentes que antes estaban
en `Paciente` (antecedentes médicos, alergias, medicamentos) se copiaron a la primera versión de
`Antecedentes` en la migración `clinica.0004` y se quitaron de `Paciente`.
