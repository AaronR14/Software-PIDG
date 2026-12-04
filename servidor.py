"""Servidor del consultorio en la red local (sin internet).

Se ejecuta en UNA PC fija del consultorio. Los demás equipos (los 6
odontólogos y recepción) entran con el navegador a la dirección que muestra
al arrancar, por ejemplo http://consultorio-pc:8000.

    python servidor.py                # arranca el servidor
    python servidor.py --puerto 8080  # otro puerto
    python servidor.py --respaldar    # solo respalda (para el Programador de tareas)

Al arrancar: aplica las migraciones pendientes y hace el respaldo del día si
todavía no existe. La configuración se lee de `servidor.env` dentro de la
carpeta de datos (ver docs/despliegue-red-local.md). La carpeta de datos es
CONSULTORIO_DATOS o, si no está definida, `ConsultorioDatos` en la carpeta
del usuario.
"""

import argparse
import os
import socket
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent


def carpeta_datos():
    return Path(os.environ.get("CONSULTORIO_DATOS") or Path.home() / "ConsultorioDatos")


def leer_config(archivo: Path):
    """Lee líneas CLAVE=valor de servidor.env (ignora vacías y comentarios)."""
    config = {}
    if archivo.exists():
        for linea in archivo.read_text(encoding="utf-8").splitlines():
            linea = linea.strip()
            if linea and not linea.startswith("#") and "=" in linea:
                clave, valor = linea.split("=", 1)
                config[clave.strip()] = valor.strip()
    return config


def preparar_entorno(datos: Path):
    datos.mkdir(parents=True, exist_ok=True)
    for clave, valor in leer_config(datos / "servidor.env").items():
        os.environ.setdefault(clave, valor)
    os.environ["CONSULTORIO_DATOS"] = str(datos)
    os.environ.setdefault("DJANGO_DEBUG", "false")
    os.environ.setdefault("DJANGO_HTTPS", "false")
    os.environ.setdefault("DJANGO_ALLOWED_HOSTS", "*")
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "consultorio.settings")


def direcciones(puerto):
    nombre = socket.gethostname()
    ips = set()
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("10.255.255.255", 1))  # no envía nada; solo elige la interfaz de red
            ips.add(s.getsockname()[0])
    except OSError:
        pass
    return [f"http://{nombre}:{puerto}"] + [f"http://{ip}:{puerto}" for ip in sorted(ips)]


def main():
    parser = argparse.ArgumentParser(description="Servidor del consultorio en la red local")
    parser.add_argument("--puerto", type=int, default=int(os.environ.get("CONSULTORIO_PUERTO", "8000")))
    parser.add_argument("--respaldar", action="store_true", help="Solo hacer un respaldo y salir.")
    parser.add_argument("--solo-este-pc", action="store_true", help="No aceptar conexiones de otros equipos.")
    args = parser.parse_args()

    sys.path.insert(0, str(BASE_DIR))
    datos = carpeta_datos()
    preparar_entorno(datos)

    import django
    from django.core.management import call_command

    django.setup()
    if args.respaldar:
        call_command("respaldar")
        return
    call_command("migrate", interactive=False, verbosity=0)
    call_command("collectstatic", interactive=False, verbosity=0)
    try:
        call_command("respaldar", si_falta=True)
    except Exception as e:  # un respaldo fallido no debe impedir atender
        print(f"AVISO: no se pudo hacer el respaldo del día: {e}")

    from waitress import serve

    from consultorio.wsgi import application

    host = "127.0.0.1" if args.solo_este_pc else "0.0.0.0"
    print(f"Datos en {datos}")
    print("Consultorio listo. Desde los otros equipos entra a:")
    for url in direcciones(args.puerto):
        print(f"   {url}")
    print("Deja esta ventana abierta. Para detener: Ctrl+C.")
    serve(application, host=host, port=args.puerto, threads=12, _quiet=True)


if __name__ == "__main__":
    main()
