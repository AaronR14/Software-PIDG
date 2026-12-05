# Órdenes de exámenes de laboratorio

Para pedirle al paciente exámenes de laboratorio clínico (sangre, orina…). Funcionan **como un récipe**: se
emiten, se imprimen con los datos y la firma del odontólogo y quedan guardados en la ficha.

## Cómo se usa

1. En la ficha del paciente, pestaña **Exámenes de laboratorio** → *Nueva orden de exámenes*.
2. Se marcan los exámenes, agrupados por categoría (hematología, coagulación, química, serología, hormonas,
   orina). El botón **Marcar preoperatorio** marca de una vez los del perfil preoperatorio (hematología
   completa, PT, PTT, glicemia, urea, creatinina, VIH y VDRL) y propone «Ayuno de 8 horas».
3. Los que no estén en la lista se escriben en «Otros exámenes» y quedan en la lista para la próxima vez.
4. Motivo (opcional) e indicaciones para el paciente.
5. **Imprimir (PDF media carta)**: mismo encabezado, firma y pie que los récipes (datos en *Mis datos y firma*).

Una orden emitida no se edita: se anula con motivo y se usa «Hacer otra igual». Solo la ven los odontólogos.

La lista de exámenes (nombre, categoría, si es parte del preoperatorio) se edita desde «Lista de exámenes» en la
pestaña. La lista inicial está en `apps/examenes/datos/examenes.csv`.
