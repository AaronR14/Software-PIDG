"""Carga o actualiza el catálogo de prestaciones desde un CSV.

    python manage.py cargar_prestaciones                 # lista de ejemplo
    python manage.py cargar_prestaciones mis_precios.csv  # lista propia
    python manage.py cargar_prestaciones --si-vacio       # solo si no hay ninguna (lo usa build.sh)

Columnas: codigo, nombre, categoria, precio, por_diente (si/no), usa_caras (si/no) y
marca_odontograma (opcional, un hallazgo del odontograma) y control (opcional: cuándo
llamar al paciente a control, p. ej. «6 meses», «15 días», «2 semanas», «1 año»; vacío = no
pide control; también se acepta la columna antigua control_meses con un número). Se busca por
código: si existe se actualiza, si no se crea. Las prestaciones que no
están en el CSV no se tocan (desactívalas desde Administración).
Los precios ya puestos en un plan no cambian: cada ítem guarda su precio.
"""

import csv
from decimal import Decimal, InvalidOperation
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from apps.clinica.models import Prestacion
from apps.controles import intervalos

EJEMPLO = Path(__file__).resolve().parents[2] / "datos" / "prestaciones_ejemplo.csv"
SI = {"si", "sí", "s", "x", "1", "true", "verdadero"}


def _control(fila, n):
    """Columna opcional control («6 meses»): si el CSV no la trae, no se toca lo que ya hay."""
    columna = "control" if "control" in fila else "control_meses" if "control_meses" in fila else None
    if not columna:
        return {}
    try:
        cantidad, unidad = intervalos.leer(fila[columna])
    except ValueError:
        raise CommandError(f"Línea {n}: control inválido «{fila[columna]}» (p. ej. «6 meses», «15 días», «1 año»).")
    return {"control_cantidad": cantidad, "control_unidad": unidad}


class Command(BaseCommand):
    help = "Carga o actualiza los tratamientos y sus precios desde un CSV."

    def add_arguments(self, parser):
        parser.add_argument("archivo", nargs="?", default=str(EJEMPLO))
        parser.add_argument("--si-vacio", action="store_true", help="No hace nada si ya hay tratamientos.")

    @transaction.atomic
    def handle(self, archivo, si_vacio=False, **opciones):
        if si_vacio and Prestacion.objects.exists():
            self.stdout.write("Ya hay tratamientos: no se cargó nada.")
            return
        ruta = Path(archivo)
        if not ruta.exists():
            raise CommandError(f"No existe {ruta}")
        creadas = actualizadas = 0
        with ruta.open(encoding="utf-8-sig", newline="") as f:
            for n, fila in enumerate(csv.DictReader(f), start=2):
                fila = {(k or "").strip().lower(): (v or "").strip() for k, v in fila.items()}
                codigo, nombre = fila.get("codigo"), fila.get("nombre")
                if not codigo or not nombre:
                    raise CommandError(f"Línea {n}: faltan código o nombre.")
                try:
                    precio = Decimal(fila.get("precio", "").replace(",", "."))
                except InvalidOperation:
                    raise CommandError(f"Línea {n}: precio inválido «{fila.get('precio')}».")
                _, creada = Prestacion.objects.update_or_create(codigo=codigo, defaults={
                    "nombre": nombre,
                    "categoria": fila.get("categoria", ""),
                    "precio": precio,
                    "por_diente": fila.get("por_diente", "si").lower() in SI,
                    "usa_caras": fila.get("usa_caras", "no").lower() in SI,
                    "hallazgo_odontograma": fila.get("marca_odontograma", ""),
                    **_control(fila, n),
                    "activo": True,
                })
                creadas += creada
                actualizadas += not creada
        self.stdout.write(self.style.SUCCESS(f"Tratamientos: {creadas} nuevas, {actualizadas} actualizadas."))
