# Software PIDG · Consultorio odontológico

Software web para un consultorio odontológico pequeño: agenda, pacientes, ficha clínica,
odontograma, planes de tratamiento con presupuesto y cobros.

Se usa con el navegador, desde el consultorio o desde casa, con usuario y contraseña. No es una web
pública: los pacientes no tienen acceso. Lo usan los 6 odontólogos para las historias clínicas y la
recepción para la administración, todos sobre la misma base de datos en la nube.

**Stack:** Python 3.13 y Django 5.2 (LTS, con soporte hasta 2028), PostgreSQL, páginas renderizadas en
el servidor. Despliegue propuesto en Render (ver [docs/despliegue-nube.md](docs/despliegue-nube.md));
nada se ha desplegado ni contratado todavía.

## Para desarrollar

```bash
python3 -m venv .venv
source .venv/bin/activate          # En Windows: .venv\Scripts\activate
pip install -r requirements.txt
python manage.py migrate
python manage.py crear_usuario aaron --rol odontologo --nombre Aaron --admin
python manage.py crear_usuario recepcion --rol recepcion
python manage.py runserver
```

Abre http://127.0.0.1:8000 y entra con uno de los usuarios.

Pruebas: `python manage.py test tests`

## Estructura

| Carpeta | Qué contiene |
| --- | --- |
| `consultorio/` | Configuración (lee variables de entorno, ver `.env.example`) |
| `render.yaml`, `build.sh` | Plano de despliegue en Render |
| `apps/cuentas/` | Usuario con rol, login, permisos y la base `Anulable` |
| `apps/pacientes/` | Paciente |
| `apps/agenda/` | Cita |
| `apps/clinica/` | Prestación, plan, ítem, evolución, odontograma, archivo |
| `apps/caja/` | Pago |
| `templates/` | Plantillas HTML |
| `docs/modelo-datos.md` | Modelo de datos, anulación, versiones y roles |
| `docs/ficha-clinica.md` | Ficha clínica: pestañas, supuestos y cómo ajustar los campos |
| `docs/despliegue-nube.md` | Dónde alojarlo, costos y cómo se protegen los datos clínicos |

## Roles

- **Odontólogo:** todo.
- **Recepción:** agenda, datos básicos de pacientes y caja. No ve antecedentes médicos ni la ficha clínica.

## Reglas que no se rompen

- **Nada clínico ni de caja se borra.** Pagos, evoluciones, exámenes, registros del odontograma, ítems y
  archivos se anulan con motivo, usuario y fecha. Los antecedentes guardan una versión nueva en cada cambio.
- Toda apertura de una ficha clínica queda registrada (quién, cuándo, desde qué IP).
- 5 intentos de contraseña fallidos bloquean ese usuario 30 minutos.
