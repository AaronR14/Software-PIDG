# Controles (recall)

La pestaña **Controles** es la lista de pacientes a quienes toca llamar para un control o una limpieza.
La usan recepción y los odontólogos. El programa no escribe ni llama a nadie solo: una persona llama,
anota qué pasó y, si el paciente acepta, agenda la cita desde la misma fila.

## Cómo entra un paciente a la lista

1. **Solo, por el tratamiento.** Cada tratamiento de la lista de precios tiene «Citar a control a los
   (meses)». Al marcarlo como realizado en una evolución, el paciente entra a la lista pasados esos meses.
   En la lista de ejemplo: limpieza y flúor 6 meses, raspado 3, endodoncias 6, implante 6, prótesis
   removible y total 12. Se cambia en **Precios → Editar** (o con la columna `control_meses` del CSV).
   - Varios ítems del mismo tratamiento en una sesión dan un solo control con los dientes:
     «Control de endodoncia (11, 36)».
   - Un tratamiento de boca completa (limpieza) cierra el control de limpieza que estuviera pendiente:
     ya se hizo, ahora toca la siguiente.
2. **En la evolución.** El bloque «Control» deja fijar la fecha (botones de 1, 3, 6 meses o 1 año) y
   para qué. Ahí mismo se marcan los controles que se cumplieron en esa sesión.
3. **A mano.** Botón «Nuevo control» en la lista o en la ficha del paciente (Datos y citas).

## La lista

- **Por contactar:** a quién toca llamar. Filtros: cuándo le toca (ya le toca, próximos 30 o 90 días,
  todos), odontólogo, búsqueda por paciente/cédula/teléfono/motivo y «solo los que nadie ha llamado».
  Muestra hace cuántos días le tocaba, el último intento de contacto y cuántos van.
- **Anotar llamada:** cómo (llamada, mensaje, correo, en persona) y qué pasó. «Pidió que lo llamen más
  adelante» pide la fecha: hasta entonces no aparece. «No desea el control» lo cierra.
- **Agendar cita:** abre la cita nueva con paciente, odontólogo y motivo llenos (y la casilla del correo
  con la cita, si el correo está configurado). Al guardar, el control pasa a **Agendados**.
- **Ya tiene cita:** si el paciente ya tiene una cita futura, se avisa en la fila y se puede unir al
  control con «Es para este control».
- **Descartar** con motivo (se mudó, lo ve otro odontólogo…). Se puede volver a abrir desde «Hechos y
  descartados».

La cita manda: si la cita del control se marca **atendida**, el control queda hecho; si se **cancela** o
**no asistió**, vuelve a «Por contactar» con el aviso.

El número rojo en la pestaña son los pacientes a quienes ya les toca y nadie ha agendado.
