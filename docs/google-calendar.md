# Próxima cita y Google Calendar

## Agendar la próxima cita desde la evolución

En **Ficha → Evoluciones**, debajo del texto de la sesión, está **Próxima cita**:

1. Marca **Agendar la próxima cita**. Aparecen odontólogo, fecha, hora, duración y motivo.
2. El odontólogo viene puesto con quien escribe la evolución; se puede cambiar por otro.
3. El motivo se sugiere con lo que sigue del plan de tratamiento: los ítems pendientes de la primera fase
   que tenga pendientes, sin contar los que se marcan como realizados en esta misma sesión. Se puede
   escribir otro. Si se deja vacío, se guarda el sugerido.
4. **Guardar evolución** guarda las dos cosas juntas. Si la cita tiene un problema (falta la hora, o el
   odontólogo ya tiene ese horario ocupado), no se guarda nada y se muestra el aviso, sin perder lo escrito.
   Para agendar aunque se cruce, marca «Agendar aunque se cruce».

La cita queda en la agenda como cualquier otra, unida al plan de tratamiento. Si el paciente ya tiene citas
futuras, se muestran encima para no agendar dos veces.

## Google Calendar del consultorio

Cada cita del programa (creada desde la agenda o desde la evolución) se copia sola al Google Calendar del
consultorio. Es opcional: sin configurarlo, todo funciona igual y no se llama a Google.

### Supuestos (se pueden cambiar)

| Tema | Cómo quedó | Por qué |
| --- | --- | --- |
| Quién manda | **El programa.** Google es una copia para ver la agenda en el teléfono. Lo que se cambie a mano en Google no vuelve al programa y se pisa en el siguiente cambio de esa cita. | Sincronizar en los dos sentidos duplica citas y choques; la agenda con choques por odontólogo vive en el programa. |
| Cómo se conecta | **Cuenta de servicio** de Google (un usuario "robot") con la que se comparte el calendario. | No vence ni pide volver a iniciar sesión. Con OAuth normal, mientras la app está "en prueba" Google corta el acceso cada 7 días y hay que volver a iniciar sesión. |
| Cuántos calendarios | **Uno solo** para todo el consultorio. Cada evento dice `Paciente · Odontólogo` y lleva un color fijo por odontólogo. | Recepción ve todo en una vista; cada odontólogo puede filtrar por color. Un calendario por odontólogo se puede agregar después. |
| Mover | Se actualiza el mismo evento (fecha, hora, odontólogo, motivo). | No se duplica. |
| Cancelar | El evento **se borra** del calendario. Si la cita se reactiva, se crea de nuevo. | Un hueco cancelado no debe ocupar el calendario. |
| No asistió / atendida | El evento se queda, con «No asistió ·» o «✓» delante del nombre. | Queda el historial del día. |
| Qué datos van a Google | Nombre del paciente, odontólogo, hora, motivo y estado. **No** van teléfono, cédula ni datos clínicos. El motivo se puede quitar con `GOOGLE_CALENDAR_DETALLE=false`. | El motivo («Endodoncia 36») es un dato de salud; queda a criterio del consultorio. |
| Si Google falla | La cita se guarda igual y sale un aviso. Se reintenta desde el menú **Google Calendar** (solo administrador). | Una caída de internet no puede impedir agendar. |

### Qué tiene que hacer Aaron en Google (una sola vez, unos 15 minutos)

Hazlo con la cuenta de Google **del consultorio** (la dueña del calendario). Todo es gratis.

**1. Crear un calendario para las citas** (recomendado, para que el programa no toque otros eventos)

1. Abre [calendar.google.com](https://calendar.google.com).
2. A la izquierda, junto a **Otros calendarios**, pulsa **+** → **Crear calendario**.
3. Nombre: `Citas consultorio`. Zona horaria: **(GMT-04:00) Caracas**. **Crear calendario**.

**2. Crear el usuario robot (cuenta de servicio)**

1. Abre [console.cloud.google.com](https://console.cloud.google.com) con la misma cuenta y acepta las condiciones.
2. Arriba, en el selector de proyectos → **Proyecto nuevo** → nombre `consultorio-pidg` → **Crear**.
3. Con ese proyecto elegido, busca **Google Calendar API** en la barra de búsqueda → **Habilitar**.
4. Menú → **IAM y administración** → **Cuentas de servicio** → **Crear cuenta de servicio**.
   Nombre: `agenda-consultorio` → **Crear y continuar** → **Listo** (no hace falta darle roles).
5. Copia el correo que aparece, del tipo `agenda-consultorio@consultorio-pidg.iam.gserviceaccount.com`.
6. Entra en esa cuenta → pestaña **Claves** → **Agregar clave** → **Crear clave nueva** → **JSON** → **Crear**.
   Se descarga un archivo `.json`. **Es una contraseña:** no lo envíes por correo ni WhatsApp, no lo subas
   a GitHub y guárdalo fuera de la carpeta del programa (por ejemplo `C:\Users\USUARIO\Documents\claves\`).
   Renómbralo `google-calendar.json`.

> Si el consultorio usa Google Workspace (correo con dominio propio) y Google no deja crear la clave,
> el administrador de Workspace debe permitir "creación de claves de cuentas de servicio" para ese proyecto.

**3. Compartir el calendario con el robot**

1. En Google Calendar, pasa el ratón sobre `Citas consultorio` → **⋮** → **Configuración y uso compartido**.
2. En **Compartir con personas o grupos específicos** → **Agregar personas** → pega el correo del robot.
3. Permiso: **Realizar cambios en eventos** → **Enviar**.
4. Más abajo, en **Integrar el calendario**, copia el **ID de calendario** (termina en `@group.calendar.google.com`).
5. Comparte también el calendario con los odontólogos y recepción (solo **Ver todos los detalles**) para
   que lo vean en sus teléfonos.

**4. Poner los dos datos en el programa**

En el servidor de Render (cuando esté contratado):

1. Servicio `consultorio` → **Environment** → **Secret Files** → **Add Secret File**:
   nombre `google-calendar.json`, contenido: abre el `.json` con el Bloc de notas, copia todo y pégalo.
2. En **Environment Variables**: `GOOGLE_CALENDAR_ID` = el ID del paso 3.4.
   (`GOOGLE_CALENDAR_CREDENCIALES` ya viene en `render.yaml` como `/etc/secrets/google-calendar.json`).
3. **Save Changes**. Render reinicia el programa.

Para probarlo antes en tu PC (PowerShell, en la carpeta del programa):

```powershell
$env:GOOGLE_CALENDAR_ID = "xxxxxxxx@group.calendar.google.com"
$env:GOOGLE_CALENDAR_CREDENCIALES = "C:\Users\USUARIO\Documents\claves\google-calendar.json"
python manage.py runserver
```

**5. Comprobar**

Entra como administrador → menú **Google Calendar** → **Probar conexión**. Debe decir «Conexión correcta».
Luego **Reenviar todas desde hoy** para copiar las citas que ya estaban agendadas. Desde ahí en adelante,
cada cita nueva, movida o cancelada se actualiza sola.

También por consola: `python manage.py sincronizar_google_calendar --probar` y
`python manage.py sincronizar_google_calendar --todas`.

### Si algo falla

- **«Google respondió 404» o «403»**: el calendario no está compartido con el correo del robot, o el permiso
  no es «Realizar cambios en eventos», o el ID de calendario está mal copiado.
- **«No se encuentra el archivo de credenciales»**: la ruta de `GOOGLE_CALENDAR_CREDENCIALES` no existe.
- **«No se pudo conectar con Google»**: sin internet en ese momento. Reintenta desde **Google Calendar**.
- Para desconectar: borra `GOOGLE_CALENDAR_ID` en Render. Para revocar el acceso del todo, borra la clave
  en la consola de Google (Cuentas de servicio → Claves) o deja de compartir el calendario.

### Detalles técnicos

- Código: `apps/agenda/google_calendar.py` (API REST de Calendar v3 con `google-auth`, permiso
  `calendar.events`), señal en `apps/agenda/signals.py`.
- La copia se hace al confirmar el guardado de la cita (`transaction.on_commit`), con 10 s de espera máxima.
- El id del evento lo genera el programa y se guarda en la cita (`google_evento_id`): reintentar no duplica.
  Cada evento lleva `pidg_cita=<id de la cita>` en sus propiedades privadas.
- Enviar el recordatorio de WhatsApp o cambiar las notas no toca el calendario.
