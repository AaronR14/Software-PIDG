# Las citas de cada odontólogo en el calendario de su teléfono

Cuando se agenda una cita en el programa, el odontólogo la ve sola en el calendario de su teléfono
(Google Calendar o el Calendario del iPhone). Si la cita se mueve, cambia de paciente o de motivo, se
actualiza; si se cancela o pasa a otro odontólogo, desaparece de su calendario. **No hay que marcar
nada al agendar.**

**Costo: cero.** Usa el mismo Gmail del consultorio que envía las citas a los pacientes
(ver `docs/correo-citas.md`). Cada cambio es un correo; Gmail gratis permite unos 500 al día.

## Cómo funciona

El programa le manda al odontólogo una *invitación de calendario* desde el correo del consultorio
(un archivo `.ics`, el mismo formato que usan Google y Outlook para invitar a reuniones). El calendario
del teléfono la agrega solo. Cada cita tiene un identificador fijo, así que los cambios mueven el mismo
evento en lugar de duplicarlo.

| En el programa | En el calendario del odontólogo |
|---|---|
| Se agenda la cita (agenda, Próxima cita en la evolución, controles) | Aparece |
| Cambia fecha, hora, paciente o motivo | Se mueve o se corrige |
| Pasa a otro odontólogo | Se quita del anterior y aparece en el nuevo |
| Se cancela | Se quita |
| Se confirma, se marca atendida o «no asistió», se cambian las notas | No cambia nada (no se envía correo) |

El evento lleva **nombre del paciente y motivo** de la cita, porque es para uso interno. Nunca
antecedentes, diagnósticos, cédula ni montos.

## Configurarlo (administrador, una sola vez)

1. Entra al menú **Correo** → sección **Calendario de cada odontólogo**.
2. Escribe el correo del calendario que cada odontólogo usa en su teléfono:
   - Si usa **Google Calendar** (Android o iPhone): su Gmail.
   - Si usa el **Calendario del iPhone con iCloud**: su correo de iCloud (el de su Apple ID).
3. Deja marcada la casilla **Activo** y pulsa **Guardar calendarios**.
4. Pulsa **Enviar prueba**. En unos minutos debe aparecer en su calendario un evento «Prueba del programa
   del consultorio» dentro de una hora. Si aparece, listo; puede borrarlo.
5. Si ya había citas agendadas, pulsa **Enviar sus N próximas citas** para que también le lleguen.

Para que deje de recibirlas, desmarca **Activo** (o borra el correo). Las que ya tenía se quedan.

## Si la prueba no aparece en el calendario

- **Gmail / Google Calendar**: Google solo agrega solas las invitaciones de remitentes conocidos. El
  odontólogo debe agregar el correo del consultorio a sus **Contactos**, o en Google Calendar (en la
  computadora) ir a ⚙ **Configuración** → **Configuración de eventos** → **Agregar invitaciones a mi
  calendario** → **De todos**. Mientras tanto la invitación llega a su Gmail y se agrega con un toque.
  Revisa también la carpeta de spam la primera vez.
- **iPhone con iCloud**: en icloud.com → Calendario → Configuración → Invitaciones, debe estar
  «Notificaciones en la app». La cita aparece en el calendario como invitación.
- Si el correo del consultorio no está configurado, no se envía nada: primero sigue `docs/correo-citas.md`.

Si un envío falla (sin internet), la cita se guarda igual y sale un aviso. Para reintentar, abre la cita
y pulsa **Guardar**. El menú **Correo** lista las citas que no llegaron al calendario.

## Por qué no un Google Calendar del consultorio

Antes el programa podía copiar todas las citas a un Google Calendar del consultorio con una cuenta de
servicio de Google. Se quitó: pedía crear un proyecto en Google Cloud y compartir calendarios, y la
agenda del programa ya cumple esa función. Las invitaciones por correo llegan a cualquier calendario
(Google, iPhone, Outlook) y solo piden el correo de cada odontólogo.
