# Software PIDG · Consultorio odontológico

Software web para un consultorio odontológico pequeño: agenda, pacientes, ficha clínica,
odontograma, planes de tratamiento con presupuesto y cobros.

Se usa con el navegador, con usuario y contraseña. No es una web pública: los pacientes no tienen
acceso. Lo usan los 6 odontólogos para las historias clínicas y la recepción para la administración,
todos sobre la misma base de datos.

**Cómo se instala:** cada PC abre el programa como una app con su propia ventana (instalada desde Edge
o Chrome, sin instalar nada más), y los datos están en la nube: base de datos Neon (plan gratuito) y un
servidor pequeño en Render (~USD 8 al mes). Plan, costos, seguridad y respaldos en
[docs/despliegue-nube.md](docs/despliegue-nube.md). Nada se ha contratado.

**Stack:** Python 3.13 y Django 5.2 (LTS, con soporte hasta 2028), PostgreSQL (SQLite para desarrollar),
páginas renderizadas en el servidor.

## Para desarrollar

```bash
python3 -m venv .venv
source .venv/bin/activate          # En Windows: .venv\Scripts\activate
pip install -r requirements.txt
python manage.py migrate
python manage.py crear_usuario aaron --rol odontologo --nombre Aaron --admin
python manage.py crear_usuario recepcion --rol recepcion
python manage.py cargar_prestaciones   # lista de precios de ejemplo
python manage.py runserver
```

Abre http://127.0.0.1:8000 y entra con uno de los usuarios.

Pruebas: `python manage.py test tests`

## Estructura

| Carpeta | Qué contiene |
| --- | --- |
| `consultorio/` | Configuración (lee variables de entorno, ver `.env.example`) |
| `render.yaml`, `build.sh` | Plano del servidor en Render (la base va en Neon) |
| `apps/cuentas/` | Usuario con rol, login, permisos y la base `Anulable` |
| `apps/pacientes/` | Paciente |
| `apps/agenda/` | Cita |
| `apps/clinica/` | Prestación, plan, ítem, evolución, odontograma, archivo |
| `apps/caja/` | Pago, recibo y cierre de caja |
| `apps/tecnico/` | Técnicos dentales y órdenes de trabajo en PDF |
| `apps/examenes/` | Órdenes de exámenes de laboratorio clínico en PDF |
| `apps/controles/` | Controles (recall) y registro de llamadas |
| `apps/firmas/` | Consentimientos informados, firmas de pacientes (PC o teléfono con QR) |
| `templates/` | Plantillas HTML |
| `docs/modelo-datos.md` | Modelo de datos, anulación, versiones y roles |
| `docs/ficha-clinica.md` | Ficha clínica: pestañas, supuestos y cómo ajustar los campos |
| `docs/anexos-clinicos.md` | Anexos por especialidad: endodoncia, periodontograma, ortodoncia, cirugía y rehabilitación |
| `docs/plan-tratamiento.md` | Plan de tratamiento, presupuesto en PDF y cómo cargar la lista de precios |
| `docs/proxima-cita.md` | Agendar la próxima cita desde la evolución |
| `docs/calendario-odontologos.md` | Las citas de cada odontólogo, solas en el calendario de su teléfono |
| `docs/firmas.md` | Firmas de pacientes en la PC o con el teléfono, consentimientos y red para el QR |
| `docs/correo-citas.md` | Correo al paciente con su cita (botones de Google/Outlook y .ics) y cómo configurar el Gmail del consultorio |
| `docs/examenes.md` | Órdenes de exámenes de laboratorio (sangre, orina), como un récipe |
| `docs/tecnico-dental.md` | Órdenes al técnico dental en PDF, como un récipe (el pago al técnico dental va aparte) |
| `docs/controles.md` | Controles (recall): a quién llamar para control o limpieza, anotar llamadas y agendar |
| `docs/caja.md` | Cobros, medios de pago, recibo, caja del día, cierre y supuestos |
| `docs/despliegue-nube.md` | App en cada PC y datos en la nube: costos, seguridad, respaldos e instalación |

## Navegación

Al entrar se abre directamente la agenda de la semana. Todo se maneja desde el menú vertical de la izquierda
(`templates/_menu_lateral.html`), con tres partes:

- Cada sección se pliega con su chevron y el programa recuerda, por usuario, cuáles dejó cerradas; la sección de la página abierta siempre se ve. Administración empieza plegada.
- **Administración del consultorio** (solo el administrador): Cobros del día, Pago a odontólogos (liquidación),
  Porcentajes, Precios, Correo, Respaldo y **Software** (el panel de opciones del programa, antes «Administración»).
  Inventario y Gastos aparecen como «pronto»: todavía no existen.
- **Consultorio** (todos): Citas de hoy, Agenda (con vista de día, semana y mes), Pacientes y Controles.
  Recepción ve además **Caja del día**, porque cobra y cierra la caja.
- **Ayuda** (abajo, para todos): a quién llamar si algo falla. Número: 0412-3128017 (se cambia con `CONSULTORIO_SOPORTE_TELEFONO`).

En pantallas angostas el menú se esconde y se abre con el botón ☰ de arriba.

## Roles

- **Odontólogo:** todo.
- **Recepción:** agenda, datos básicos de pacientes, caja y presupuestos en PDF. No ve antecedentes médicos
  ni la ficha clínica, ni edita planes.

## Reglas que no se rompen

- **Nada clínico ni de caja se borra.** Pagos, firmas, consentimientos, evoluciones, exámenes, registros del odontograma, ítems y
  archivos se anulan con motivo, usuario y fecha. Los antecedentes guardan una versión nueva en cada cambio.
- Toda apertura de una ficha clínica queda registrada (quién, cuándo, desde qué IP).
- 5 intentos de contraseña fallidos bloquean ese usuario 30 minutos.
- Respaldo: descarga semanal desde el menú **Respaldo** (solo administrador) o `python manage.py respaldar`,
  y una prueba de restauración al mes.
