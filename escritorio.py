"""Abre el Consultorio como programa de escritorio.

Uso:
    python escritorio.py          # ventana propia, solo este PC
    python escritorio.py --red    # además, otros PCs del consultorio pueden
                                  # entrar con el navegador a http://<este-pc>:8765

Los datos quedan en la carpeta `Consultorio` de tu usuario (o en la que diga
CONSULTORIO_DATOS): base de datos, archivos de pacientes y respaldos diarios.
Si defines CONSULTORIO_RESPALDO_EXTRA (un pendrive o una carpeta de Google
Drive/OneDrive), el respaldo del día también se copia ahí.
"""

import argparse
import os
import socket
import sys
import threading
import time
from pathlib import Path


def carpeta_datos():
    return Path(os.environ.get("CONSULTORIO_DATOS", Path.home() / "Consultorio"))


def puerto_libre():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def esperar(puerto, segundos=20):
    fin = time.time() + segundos
    while time.time() < fin:
        try:
            with socket.create_connection(("127.0.0.1", puerto), timeout=0.5):
                return True
        except OSError:
            time.sleep(0.2)
    return False


def preparar():
    datos = carpeta_datos()
    datos.mkdir(parents=True, exist_ok=True)
    os.environ["CONSULTORIO_ESCRITORIO"] = "1"
    os.environ["CONSULTORIO_DATOS"] = str(datos)
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "consultorio.settings")

    import django
    from django.conf import settings
    from django.core.management import call_command

    django.setup()

    from apps.cuentas.respaldo import respaldar

    base = Path(settings.DATABASES["default"]["NAME"])
    respaldar(base, settings.RESPALDOS_DIR, os.environ.get("CONSULTORIO_RESPALDO_EXTRA"))
    call_command("migrate", interactive=False, verbosity=0)
    return datos


def servir(host, puerto):
    from waitress import serve

    from consultorio.wsgi import application

    serve(application, host=host, port=puerto, threads=8, _quiet=True)


def main():
    parser = argparse.ArgumentParser(description="Consultorio odontológico")
    parser.add_argument("--red", action="store_true", help="Permite entrar desde otros PCs de la red local.")
    parser.add_argument("--sin-ventana", action="store_true", help="Solo el servidor; abre el navegador tú.")
    args = parser.parse_args()

    datos = preparar()
    host = "0.0.0.0" if args.red else "127.0.0.1"
    puerto = 8765 if args.red else puerto_libre()
    threading.Thread(target=servir, args=(host, puerto), daemon=True).start()
    if not esperar(puerto):
        sys.exit("No se pudo iniciar el servidor local.")

    url = f"http://127.0.0.1:{puerto}/"
    print(f"Consultorio en {url} · datos en {datos}")
    if args.sin_ventana:
        try:
            while True:
                time.sleep(3600)
        except KeyboardInterrupt:
            return

    import webview

    from django.conf import settings

    webview.create_window(settings.CONSULTORIO_NOMBRE, url, width=1280, height=820, min_size=(1000, 650))
    webview.start()


if __name__ == "__main__":
    main()
