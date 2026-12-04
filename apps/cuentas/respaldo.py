"""Respaldo de la base de datos y de los archivos clínicos.

- SQLite: copia con la API de respaldo de SQLite (segura con la base en uso).
- PostgreSQL: `pg_dump` en formato personalizado (se restaura con `pg_restore`).
- Archivos (Rx, fotos): se copian los nuevos o cambiados a respaldos/archivos.

Se guardan los últimos N respaldos de la base y, si hay carpeta extra (disco
externo o carpeta sincronizada con la nube), se copia ahí también.
"""

import os
import shutil
import sqlite3
import subprocess
from datetime import datetime
from pathlib import Path


class ErrorRespaldo(Exception):
    pass


def _respaldar_sqlite(origen: Path, destino: Path):
    con = sqlite3.connect(origen)
    copia = sqlite3.connect(destino)
    with copia:
        con.backup(copia)
    copia.close()
    con.close()


def _respaldar_postgres(db: dict, destino: Path):
    pg_dump = os.environ.get("PG_DUMP", "pg_dump")
    entorno = dict(os.environ, PGPASSWORD=str(db.get("PASSWORD") or ""))
    cmd = [
        pg_dump, "--format=custom", "--no-owner", f"--file={destino}",
        f"--host={db.get('HOST') or 'localhost'}", f"--port={db.get('PORT') or 5432}",
        f"--username={db.get('USER') or ''}", str(db["NAME"]),
    ]
    try:
        r = subprocess.run(cmd, env=entorno, capture_output=True, text=True)
    except FileNotFoundError:
        raise ErrorRespaldo("No encuentro pg_dump. Define PG_DUMP con su ruta completa.")
    if r.returncode != 0:
        destino.unlink(missing_ok=True)
        raise ErrorRespaldo(f"pg_dump falló: {r.stderr.strip()}")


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


def respaldar(db: dict, media: Path, carpeta: Path, extra: str = "", conservar: int = 30, ahora=None):
    """Hace un respaldo y devuelve un resumen. Lanza ErrorRespaldo si falla."""
    ahora = ahora or datetime.now()
    carpeta = Path(carpeta)
    (carpeta / "base").mkdir(parents=True, exist_ok=True)
    motor = db["ENGINE"]
    sello = f"{ahora:%Y-%m-%d_%H%M}"
    if motor.endswith("sqlite3"):
        archivo = carpeta / "base" / f"consultorio-{sello}.sqlite3"
        _respaldar_sqlite(Path(db["NAME"]), archivo)
    elif "postgresql" in motor:
        archivo = carpeta / "base" / f"consultorio-{sello}.dump"
        _respaldar_postgres(db, archivo)
    else:
        raise ErrorRespaldo(f"Motor de base de datos no soportado: {motor}")

    viejos = sorted((carpeta / "base").glob("consultorio-*"))[:-conservar] if conservar else []
    for viejo in viejos:
        viejo.unlink()

    copiados = _espejar(Path(media), carpeta / "archivos")

    copia_extra = None
    if extra:
        extra = Path(extra)
        if not extra.is_dir():
            raise ErrorRespaldo(f"La carpeta extra no existe o no está conectada: {extra}")
        (extra / "base").mkdir(exist_ok=True)
        copia_extra = extra / "base" / archivo.name
        shutil.copy2(archivo, copia_extra)
        _espejar(Path(media), extra / "archivos")

    return {"archivo": archivo, "archivos_copiados": copiados, "borrados": len(viejos), "copia_extra": copia_extra}


def hay_respaldo_de_hoy(carpeta: Path, hoy=None):
    hoy = hoy or datetime.now()
    return any((Path(carpeta) / "base").glob(f"consultorio-{hoy:%Y-%m-%d}_*"))
