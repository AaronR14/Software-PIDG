# Plan: servidor en la red local del consultorio

Decisión de Aaron (4 dic 2026): empezar **sin nube y sin costo mensual**, dejando abierta la
posibilidad de pasar a la nube después. El código es el mismo en los dos casos; solo cambia dónde
corre.

## Cómo funciona

```
 [PC servidor]  ── cable ──  [router / wifi del consultorio]  ── wifi o cable ──  [PCs, laptops y tablets]
  servidor.py                                                                       navegador:
  PostgreSQL                                                                        http://consultorio-pc:8000
  ConsultorioDatos\ (archivos, respaldos)
```

- Una PC fija del consultorio guarda la base de datos y los archivos, y atiende a todos.
- Los 6 odontólogos y recepción entran con el navegador (Chrome, Edge) desde cualquier equipo de la
  red del consultorio. No hay que instalar nada en esos equipos.
- No necesita internet. Si se cae internet, el consultorio sigue trabajando.
- Desde fuera del consultorio **no** se puede entrar (ver "Más adelante").

## Qué hace falta

| Pieza | Recomendación | Costo |
| --- | --- | --- |
| PC servidor | Una PC que quede siempre encendida: Windows 10/11, disco SSD, 8 GB de RAM, conectada **por cable** al router. Puede ser una PC que ya tengan | 0 si ya existe |
| UPS (respaldo de energía) | Para que un corte de luz no apague el servidor a mitad de una escritura | ~USD 50 a 80 |
| Disco externo o pendrive | Para la copia diaria de los respaldos fuera de la PC | ~USD 20 a 60 |
| PostgreSQL | Base de datos, gratuita, se instala en la PC servidor | 0 |
| Router con IP fija para el servidor | En el router, "reserva DHCP" para la PC servidor, así su dirección no cambia | 0 |

**¿Por qué PostgreSQL y no SQLite?** SQLite funciona (y el programa lo usa si no hay PostgreSQL), pero
con 7 personas escribiendo a la vez PostgreSQL es más robusto, y es la misma base que se usaría en la
nube: pasar después es copiar un respaldo y restaurarlo.

## Instalación en la PC servidor (una vez)

1. Instalar **Python 3.13** (marcar "Add Python to PATH") y **PostgreSQL 17** (anotar la clave de `postgres`).
2. En pgAdmin o `psql`, crear el usuario y la base:
   ```sql
   CREATE USER consultorio PASSWORD 'una-clave-larga';
   CREATE DATABASE consultorio OWNER consultorio;
   ```
3. Descargar el código (`git clone https://github.com/AaronR14/Software-PIDG`) en, por ejemplo,
   `C:\Consultorio`, y en esa carpeta:
   ```bat
   python -m venv .venv
   .venv\Scripts\activate
   pip install -r requirements.txt
   ```
4. Crear la carpeta `C:\Users\<usuario>\ConsultorioDatos` y copiar ahí
   `instalacion\servidor.env.ejemplo` como `servidor.env`. Ajustar la clave de la base, la ruta de
   `pg_dump` y la carpeta del disco externo.
5. Arrancar una vez con `instalacion\iniciar-servidor.bat`. Crea las tablas y muestra la dirección
   para los demás equipos.
6. Crear los usuarios (en otra ventana, con el entorno activado y la misma carpeta de datos):
   ```bat
   python manage.py crear_usuario aaron --rol odontologo --nombre Aaron --admin
   python manage.py crear_usuario recepcion --rol recepcion
   ```
   Los demás odontólogos se pueden crear después desde **Administración**.
7. Permitir el puerto 8000 en el Firewall de Windows (Windows lo pregunta la primera vez: elegir
   "Redes privadas").
8. **Arranque automático:** en el Programador de tareas, crear una tarea "Al iniciar sesión" que ejecute
   `instalacion\iniciar-servidor.bat`.
9. **Respaldo automático:** en el Programador de tareas, crear una tarea diaria (por ejemplo 13:00 y
   19:00) que ejecute `instalacion\respaldar.bat`.

## Respaldos

- `servidor.py` hace un respaldo al arrancar si todavía no hay uno del día, y `respaldar.bat` hace los
  programados.
- Cada respaldo guarda la base (`.dump` de PostgreSQL) y copia los archivos clínicos nuevos (Rx, fotos)
  a `ConsultorioDatos\respaldos`. Se conservan los últimos 30.
- Si `CONSULTORIO_RESPALDO_EXTRA` apunta a un disco externo o a una carpeta de **Google Drive para
  escritorio**, cada respaldo se copia también ahí. Recomendado: las dos cosas, así un robo o un daño de
  la PC no se lleva los datos.
- **Probar la restauración una vez al mes** en otra PC: `pg_restore --no-owner -d consultorio_prueba
  consultorio-AAAA-MM-DD_HHMM.dump`. Un respaldo que nunca se probó no es un respaldo.

## Seguridad en la red local

Se mantiene todo lo del sistema: usuarios con clave, roles, bloqueo tras 5 intentos, registro de quién
abre cada ficha y nada clínico se borra. Además:

- **Wifi con clave fuerte (WPA2 o WPA3)** y una **red de invitados separada** para pacientes. En la
  red local el programa funciona sin HTTPS, así que nadie ajeno debe estar en la misma red que los equipos.
- La PC servidor con **usuario de Windows con contraseña**, bloqueo de pantalla y, si es Windows Pro,
  **BitLocker** activado (cifra el disco si roban la PC).
- No abrir el puerto 8000 en el router hacia internet.

## Más adelante

**Entrar desde casa sin pagar nube:** se puede instalar Tailscale (tiene plan gratuito) en la PC servidor
y en el equipo de casa. Crea una red privada cifrada entre esos equipos; el servidor sigue en el
consultorio. Requiere que el consultorio tenga internet en ese momento.

**Pasar a la nube** (ver `docs/despliegue-nube.md`), cuando el costo se justifique:

1. Crear la base y el servidor en el proveedor (el repositorio ya trae `render.yaml`).
2. Restaurar el último respaldo: `pg_restore --no-owner -d <url-de-la-base-en-la-nube> consultorio-....dump`.
3. Subir la carpeta `ConsultorioDatos\archivos` al disco del servidor en la nube.
4. Cambiar las variables (`DJANGO_HTTPS=true`, dominio). El código no cambia.
