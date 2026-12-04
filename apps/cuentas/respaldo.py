"""Respaldo diario de la base SQLite (modo escritorio)."""

import shutil
import sqlite3
from datetime import date
from pathlib import Path

CONSERVAR = 30


def respaldar(base: Path, destino: Path, extra: Path | None = None, hoy: date | None = None):
    """Copia la base a `destino/consultorio-AAAA-MM-DD.sqlite3` una vez al día.

    Usa la API de respaldo de SQLite, que es segura aunque la base esté en uso.
    Guarda los últimos 30 respaldos y, si se indica, copia el del día a una
    carpeta extra (un pendrive o una carpeta sincronizada en la nube).
    Devuelve la ruta del respaldo o None si la base aún no existe.
    """
    base = Path(base)
    if not base.exists():
        return None
    hoy = hoy or date.today()
    destino = Path(destino)
    destino.mkdir(parents=True, exist_ok=True)
    archivo = destino / f"consultorio-{hoy:%Y-%m-%d}.sqlite3"
    if not archivo.exists():
        origen = sqlite3.connect(base)
        copia = sqlite3.connect(archivo)
        with copia:
            origen.backup(copia)
        copia.close()
        origen.close()
    for viejo in sorted(destino.glob("consultorio-*.sqlite3"))[:-CONSERVAR]:
        viejo.unlink()
    if extra:
        extra = Path(extra)
        if extra.is_dir():
            shutil.copy2(archivo, extra / archivo.name)
    return archivo
