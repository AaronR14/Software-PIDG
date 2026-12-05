# Controles (recall)

La pestaña **Controles** es la lista de pacientes a quienes toca llamar para un control o una limpieza.
La usan recepción y los odontólogos. El programa no escribe ni llama a nadie solo: una persona llama,
anota qué pasó y, si el paciente acepta, agenda la cita desde la misma fila.

## Cómo entra un paciente a la lista

1. **Solo, por el tratamiento del plan.** Cada tratamiento de la lista de precios tiene «Control a los
   [cantidad] [días / semanas / meses / años]». Al **agregarlo a un plan** ese tiempo se precarga en el
   formulario y se puede cambiar para ese paciente (vacío = sin control); en la tabla del plan, la columna
   «Control» deja cambiarlo mientras esté pendiente. Al marcarlo como **realizado en una evolución**, el
   paciente entra a la lista pasado ese tiempo. Ojo: escribir «limpieza» solo en el texto de la evolución
   no basta; tiene que marcarse el tratamiento del plan (o llenar el bloque «Control»).
   En la lista de ejemplo: limpieza y flúor 6 meses, raspado 3 meses, endodoncias 6 meses, implante
   6 meses, prótesis removible y total 1 año. Se cambia en **Precios → Editar** (o con la columna
   `control` del CSV: «6 meses», «15 días», «2 semanas», «1 año»).
   - Varios ítems del mismo tratamiento en una sesión dan un solo control con los dientes:
     «Control de endodoncia (11, 36)».
   - Un tratamiento de boca completa (limpieza) cierra el control de limpieza que estuviera pendiente:
     ya se hizo, ahora toca la siguiente.
2. **En la evolución.** El bloque «Control» pide «Dentro de [cantidad] [días / semanas / meses / años]»
   (calcula la fecha) o la fecha directamente, y para qué. Ahí mismo se marcan los controles que se
   cumplieron en esa sesión. Cada evolución muestra los controles que creó.
3. **A mano.** Botón «Nuevo control» en la lista o en la ficha del paciente (Datos y citas).

## La lista

- **Por contactar:** todos los controles pendientes, primero a quienes ya les toca. Filtros: cuándo le
  toca (todos, solo los que ya les toca, próximos 30 o 90 días), odontólogo, búsqueda por paciente/cédula/teléfono/motivo y «solo los que nadie ha llamado».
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
