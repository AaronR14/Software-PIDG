# Software PIDG · Consultorio odontológico

Software web para un consultorio odontológico pequeño: agenda, pacientes, ficha clínica,
odontograma, planes de tratamiento con presupuesto y cobros.

Es un **programa de escritorio**: no se publica en internet y los pacientes no tienen acceso. Lo usan
los odontólogos para las historias clínicas y la recepción para la administración.

**Stack:** Python 3.12+ y Django 5.2 (LTS, con soporte hasta 2028), dentro de una ventana propia
(pywebview) con un servidor local (waitress). Los datos van en una base SQLite en el PC.

## Usarlo como programa de escritorio

```bash
python3 -m venv .venv
source .venv/bin/activate          # En Windows: .venv\Scripts\activate
pip install -r requirements-escritorio.txt
python escritorio.py
```

La primera vez pide crear tu usuario de odontólogo. Los datos quedan en la carpeta `Consultorio` de tu
usuario (`C:\Users\<tú>\Consultorio` en Windows):

| Carpeta o archivo | Qué es |
| --- | --- |
| `consultorio.sqlite3` | La base de datos |
| `archivos/` | Rx, fotos y documentos de pacientes |
| `respaldos/` | Un respaldo por día, se guardan los últimos 30 |

Para copiar además el respaldo diario a un pendrive o a una carpeta de Google Drive u OneDrive, define
la variable `CONSULTORIO_RESPALDO_EXTRA` con esa carpeta.

**Varios PCs en el consultorio:** abre el programa con `python escritorio.py --red` en el PC principal.
Los demás entran con el navegador a `http://<nombre-o-IP-del-PC-principal>:8765`, y todos comparten los
mismos datos. El PC principal debe estar encendido.

**Crear el instalador (.exe):** en un PC con Windows, con el entorno anterior activo:

```bash
pyinstaller --name Consultorio --windowed --noconfirm ^
  --add-data "templates;templates" --add-data "static;static" ^
  --collect-submodules apps --collect-all django escritorio.py
```

El programa queda en `dist/Consultorio/`. Este paso todavía no se ha probado en Windows.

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
| `escritorio.py` | Abre el programa en su ventana, migra la base y hace el respaldo diario |
| `consultorio/` | Configuración (modo escritorio o servidor, ver `.env.example`) |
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
- Respaldo diario automático al abrir el programa. Cópialo fuera del PC (pendrive o nube) y prueba
  restaurarlo una vez al mes: basta con copiar un respaldo como `consultorio.sqlite3` con el programa cerrado.
