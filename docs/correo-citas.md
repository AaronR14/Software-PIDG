# Citas por correo a los pacientes

Al agendar una cita, el programa puede enviarle al paciente un correo con la fecha, la hora y el
odontólogo, con botones **Agregar a Google Calendar** y **Agregar a Outlook** y un archivo adjunto
`cita.ics` (iPhone, Outlook, Gmail y casi cualquier calendario). Si la cita cambia de fecha, hora u
odontólogo, o se cancela, le llega otro correo.

No hay nada automático por WhatsApp ni respuestas automáticas: si el paciente responde el correo, la
respuesta llega a la bandeja del consultorio y la contesta una persona.

**Costo: cero.** Se envía desde una cuenta Gmail del consultorio. Gmail gratis permite unos 500 correos
al día; con 6 odontólogos, aunque cada cita genere 2 o 3 correos, sobra.

![Correo de una cita nueva](capturas/correo-citas/correo-1-nueva.png)

## Cómo se usa

- Al crear una cita (desde la agenda o desde **Próxima cita** en la evolución) aparece la casilla
  **Enviar la cita por correo al paciente**. Viene marcada si el paciente tiene correo en su ficha;
  desmárcala si no quiere recibirlo. Debajo dice a qué dirección se va a enviar.
- El correo sale al guardar. Arriba de la pantalla aparece «Se envió la cita por correo a …».
- **Se envía otro correo** al cambiar fecha, hora u odontólogo («Su cita cambió», con la fecha anterior
  tachada) y al cancelar («Cita cancelada»).
- **No se envía nada** al confirmar, marcar atendida o «no asistió», ni al cambiar el motivo o las notas.
- Si se marca la casilla en una cita que ya existía, al guardar se envía la cita.
- Si el paciente no tiene correo, la cita se guarda igual y sale el aviso «no tiene correo registrado».
  Agrégalo en la ficha del paciente y vuelve a guardar la cita.
- Si el correo no sale (sin internet, contraseña mal puesta), la cita se guarda igual y sale un aviso.
  Para reintentar, abre la cita y pulsa **Guardar** otra vez. El menú **Correo** (solo administrador)
  lista las citas cuyo correo no salió.

| Cambio | Cancelación |
| --- | --- |
| ![Cambio](capturas/correo-citas/correo-2-cambio.png) | ![Cancelación](capturas/correo-citas/correo-3-cancelada.png) |

### Supuestos (se pueden cambiar)

| Tema | Cómo quedó |
| --- | --- |
| Qué datos van en el correo | Nombre del paciente, fecha, hora, odontólogo, dirección y teléfono del consultorio. **Nunca** el motivo, la cédula ni datos clínicos. |
| Casilla | Marcada por defecto cuando el paciente tiene correo. Se recuerda por cita: si se desmarca, tampoco se avisan los cambios ni la cancelación. |
| Al reprogramar | El `cita.ics` nuevo **reemplaza** la cita en el calendario del paciente (mismo identificador). Si la había guardado con el botón de Google u Outlook, tiene que borrar la anterior a mano: esos botones no permiten actualizar. El correo se lo dice. |
| Recordatorio | El evento del `.ics` trae un aviso un día antes, en el teléfono del paciente. El recordatorio por WhatsApp sigue igual, manual. |
| Hora | Formato de 12 horas («10:30 a. m.»), zona horaria de Caracas. |

## Qué tiene que hacer Aaron (una sola vez, unos 10 minutos)

### 1. Elegir la cuenta Gmail que envía

Recomendado: una cuenta **solo para el consultorio**, por ejemplo `citas.pidg@gmail.com` (crearla es
gratis en [accounts.google.com/signup](https://accounts.google.com/signup)). Esa dirección es la que ven
los pacientes, y ahí llegan sus respuestas. Revísala a diario o redirígela al correo de recepción
(Gmail → ⚙ → **Ver todos los ajustes** → **Reenvío y correo POP/IMAP**).

También sirve la cuenta Gmail que ya usa el consultorio para Google Calendar.

### 2. Activar la verificación en 2 pasos

Google solo da contraseñas de aplicación a cuentas con verificación en 2 pasos.

1. Entra en [myaccount.google.com/security](https://myaccount.google.com/security) con esa cuenta.
2. **Verificación en 2 pasos** → **Activar** y sigue los pasos (un teléfono del consultorio).

### 3. Crear la contraseña de aplicación

1. Abre [myaccount.google.com/apppasswords](https://myaccount.google.com/apppasswords).
2. Nombre: `Programa consultorio` → **Crear**.
3. Google muestra una clave de 16 letras (por ejemplo `abcd efgh ijkl mnop`). **Cópiala ahora**: no se
   vuelve a mostrar. Es una contraseña: no la mandes por WhatsApp ni la subas a GitHub.

Esta clave solo sirve para enviar correo desde el programa. Si algún día se filtra, se borra en esa misma
página y se crea otra; la contraseña normal de la cuenta no cambia.

### 4. Ponerla en el programa

En el servidor de Render (cuando esté contratado): servicio `consultorio` → **Environment** →
**Environment Variables**:

| Variable | Valor |
| --- | --- |
| `CORREO_USUARIO` | `citas.pidg@gmail.com` (la cuenta del paso 1) |
| `CORREO_CLAVE` | la clave de 16 letras del paso 3 (con o sin espacios) |
| `CONSULTORIO_DIRECCION` | la dirección como la escribirías a un paciente, ej. `Av. Bolívar Norte, C.C. …, Valencia` |
| `CONSULTORIO_TELEFONO` | el teléfono para llamar al consultorio, ej. `0241-555 1234` |
| `CONSULTORIO_MAPA` | opcional: enlace de Google Maps del consultorio (Maps → Compartir → Copiar enlace) |

**Save Changes**. Render reinicia el programa.

> El plan **Starter** de Render (el elegido) permite enviar correo. El plan **gratis** de Render bloquea
> los puertos de correo desde 2025, por eso no serviría.

Para probarlo antes en tu PC (PowerShell, en la carpeta del programa):

```powershell
$env:CORREO_USUARIO = "citas.pidg@gmail.com"
$env:CORREO_CLAVE = "abcdefghijklmnop"
$env:CONSULTORIO_DIRECCION = "Av. Bolívar Norte, Valencia"
$env:CONSULTORIO_TELEFONO = "0241-555 1234"
python manage.py runserver
```

### 5. Comprobar

Entra como administrador → menú **Correo** → escribe tu correo → **Enviar correo de prueba**. Debe llegar
en un minuto (mira también en spam). Luego agenda una cita de prueba a un paciente con tu propio correo.

## Si algo falla

- **«rechazó el usuario o la contraseña»**: la clave no es una contraseña de aplicación (la contraseña
  normal de Gmail no sirve) o `CORREO_USUARIO` no es la misma cuenta que la creó.
- **«No se pudo enviar el correo: … timed out»**: sin internet en ese momento, o el servidor no deja
  salir el correo (plan gratis de Render). Reintenta guardando la cita otra vez.
- **El correo llega a spam**: pide a los primeros pacientes que lo marquen como «No es spam»; con el uso
  Gmail lo aprende. Una cuenta nueva que envía muchos correos el primer día puede quedar en revisión.
- Para apagarlo: borra `CORREO_CLAVE` en Render. La casilla desaparece y no se envía nada.

## Otra opción gratis: Brevo

Si algún día se pasan de ~500 correos al día o quieren enviar desde un correo con dominio propio
(`citas@pidg.com`), [Brevo](https://www.brevo.com) tiene plan gratis de 300 correos al día por SMTP.
Solo cambian las variables: `CORREO_SERVIDOR=smtp-relay.brevo.com`, `CORREO_PUERTO=587`,
`CORREO_USUARIO` y `CORREO_CLAVE` con los datos SMTP que da Brevo. No hace falta tocar el código.
No es la recomendada hoy porque pide verificar el remitente y agrega pasos sin ventaja para este volumen.

## Detalles técnicos

- Código: `apps/agenda/correo.py`; plantillas `templates/agenda/correo/cita.html` y `cita.txt`.
- Envío por SMTP con el backend estándar de Django (`smtp.gmail.com:587`, TLS, 15 s de espera máxima).
  Correo HTML con versión de texto, `Reply-To` a la cuenta del consultorio.
- `.ics` con `UID` fijo por cita y `SEQUENCE` que sube en cada envío: un cambio reemplaza la cita en el
  calendario del paciente y la cancelación (`METHOD:CANCEL`) la quita. Alarma `-P1D`.
- Estado en la cita: `enviar_correo`, `correo_enviado_en`, `correo_error`, `correo_secuencia`.
- Sin `CORREO_USUARIO` y `CORREO_CLAVE` no se envía nada y la casilla no aparece.
