# Software PIDG · Consultorio odontológico

Software web para un consultorio odontológico pequeño: agenda, pacientes, ficha clínica,
odontograma, planes de tratamiento con presupuesto y cobros.

**Stack:** Python 3.12+, Django 5.2 (versión LTS, con soporte hasta 2028), PostgreSQL en producción
y SQLite para probar en local. Páginas renderizadas en el servidor, sin framework de JavaScript.

## Probarlo en tu PC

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
| `apps/cuentas/` | Usuario con rol, login, permisos y la base `Anulable` |
| `apps/pacientes/` | Paciente |
| `apps/agenda/` | Cita |
| `apps/clinica/` | Prestación, plan, ítem, evolución, odontograma, archivo |
| `apps/caja/` | Pago |
| `templates/` | Plantillas HTML |
| `docs/modelo-datos.md` | Modelo de datos, anulación, versiones y roles |

## Roles

- **Odontólogo:** todo.
- **Recepción:** agenda, datos básicos de pacientes y caja. No ve antecedentes médicos ni la ficha clínica.

## Reglas que no se rompen

- **Nada clínico ni de caja se borra.** Pagos, evoluciones, registros del odontograma, ítems y archivos
  se anulan con motivo, usuario y fecha.
- Respaldo diario de la base de datos fuera del servidor y una prueba de restauración al mes.
