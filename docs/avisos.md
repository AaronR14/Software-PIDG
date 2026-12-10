# Avisos automáticos (sin IA, sin costo)

Reglas fijas que el programa aplica solo. Nada pasa por inteligencia artificial ni por servicios de pago, y las
respuestas de los pacientes las sigue contestando una persona.

## 1. Controles del día

- **En pantalla:** al abrir la agenda, recepción y el administrador ven «Hoy toca llamar a N pacientes para su
  control y M siguen atrasados», con el botón *Ver a quién llamar*. *Ocultar hasta mañana* lo esconde ese día.
- **Por correo (opcional):** cada mañana sale la lista (nombre, teléfono, motivo, odontólogo) a los correos que el
  administrador ponga en **Correo → Avisos automáticos**. Una vez al día; si falla, se reintenta solo.

## 2. Recordatorio de cita

- **Por correo, automático:** el día antes, desde la hora fijada (7 a. m. por defecto), al paciente que tiene correo
  y la casilla «Enviar la cita por correo al paciente» en su cita. El sábado también se recuerdan las del lunes.
  No se recuerda una cita agendada o movida ese mismo día. Si la cita se mueve, se recuerda de nuevo. Lleva lo mismo
  que el correo de la cita (fecha, hora, odontólogo, dirección, .ics), nunca el motivo.
- **Por WhatsApp, a mano:** cada tarjeta de cita en la agenda tiene *Recordar por WhatsApp* (abre WhatsApp con el
  mensaje escrito; recepción solo pulsa Enviar). Las citas de mañana que nadie ha recordado llevan una campanita.
  El menú **Recordar citas** junta las de mañana con su estado: correo enviado o por salir, WhatsApp y Confirmar.
  No usa la API de WhatsApp Business (es de pago).

## Quién lo dispara

Un reloj dentro del mismo programa revisa cada 10 minutos (`apps/avisos/reloj.py`). En Render no hace falta un cron
job (cobran aparte): la revisión de salud de Render ya despierta el programa. Varias copias del programa a la vez
no duplican envíos: cada uno se aparta primero en la base de datos.

- Apagar el reloj: `AVISOS_AUTOMATICOS=0`.
- A mano o desde un cron / Programador de tareas: `python manage.py enviar_avisos` (`--ya` para no esperar la hora).
- Sin `CORREO_USUARIO` y `CORREO_CLAVE` no sale ningún correo; el aviso en pantalla y el botón de WhatsApp funcionan igual.
