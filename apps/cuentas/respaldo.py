"""Respaldo de los datos del consultorio.

El formato principal es JSON comprimido (`dumpdata`): funciona con cualquier
base (SQLite, PostgreSQL en la nube) sin instalar nada más, y se restaura con

    python manage.py migrate
    python manage.py loaddata consultorio-AAAA-MM-DD_HHMM.json.gz

Los archivos clínicos (Rx, fotos) se copian aparte, solo los nuevos o cambiados.
"""

import gzip
import io
import shutil
from pathlib import Path

from django.core.management import call_command
from django.utils import timezone

# Tablas que no hace falta respaldar: se regeneran solas.
EXCLUIR = [
    "contenttypes", "auth.permission", "sessions", "admin.logentry",
    "axes.accessattempt", "axes.accesslog", "axes.accessfailurelog",
]


class ErrorRespaldo(Exception):
    pass


def volcar_json(destino):
    """Escribe todos los datos como JSON en `destino` (archivo binario abierto)."""
    texto = io.StringIO()
    call_command("dumpdata", exclude=EXCLUIR, indent=None, stdout=texto)
    with gzip.GzipFile(fileobj=destino, mode="wb") as gz:
        gz.write(texto.getvalue().encode("utf-8"))


def nombre_respaldo(ahora=None):
    return f"consultorio-{(ahora or timezone.localtime()):%Y-%m-%d_%H%M}.json.gz"


def _espejar(origen: Path, destino: Path):
    """Copia a `destino` los archivos de `origen` que falten o hayan cambiado. No borra nada."""
    copiados = 0
    if not origen.exists():
        return copiados
    for archivo in origen.rglob("*"):
        if not archivo.is_file():
            continue
        final = destino / archivo.relative_to(origen)
        st = archivo.stat()
        if final.exists() and final.stat().st_size == st.st_size and final.stat().st_mtime >= st.st_mtime:
            continue
        final.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(archivo, final)
        copiados += 1
    return copiados


def respaldar(media: Path, carpeta: Path, extra: str = "", conservar: int = 30, ahora=None):
    """Guarda un respaldo en `carpeta` y devuelve un resumen. Lanza ErrorRespaldo si falla."""
    carpeta = Path(carpeta)
    if extra and not Path(extra).is_dir():
        raise ErrorRespaldo(f"La carpeta extra no existe o no está conectada: {extra}")
    (carpeta / "base").mkdir(parents=True, exist_ok=True)
    archivo = carpeta / "base" / nombre_respaldo(ahora)
    with open(archivo, "wb") as f:
        volcar_json(f)

    viejos = sorted((carpeta / "base").glob("consultorio-*"))[:-conservar] if conservar else []
    for viejo in viejos:
        viejo.unlink()

    copiados = _espejar(Path(media), carpeta / "archivos")

    copia_extra = None
    if extra:
        extra = Path(extra)
        (extra / "base").mkdir(exist_ok=True)
        copia_extra = extra / "base" / archivo.name
        shutil.copy2(archivo, copia_extra)
        _espejar(Path(media), extra / "archivos")

    return {"archivo": archivo, "archivos_copiados": copiados, "borrados": len(viejos), "copia_extra": copia_extra}


def hay_respaldo_de_hoy(carpeta: Path, hoy=None):
    hoy = hoy or timezone.localtime()
    return any((Path(carpeta) / "base").glob(f"consultorio-{hoy:%Y-%m-%d}_*"))
