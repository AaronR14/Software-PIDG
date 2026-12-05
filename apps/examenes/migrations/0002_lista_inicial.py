"""Carga una lista inicial de exámenes frecuentes en odontología (editable)."""

import csv
from pathlib import Path

from django.db import migrations

DATOS = Path(__file__).resolve().parent.parent / "datos"


def cargar(apps, schema_editor):
    Examen = apps.get_model("examenes", "Examen")
    with open(DATOS / "examenes.csv", encoding="utf-8") as f:
        for n, fila in enumerate(csv.DictReader(f, delimiter=";")):
            Examen.objects.get_or_create(nombre=fila["nombre"], defaults={
                "categoria": fila["categoria"], "preoperatorio": fila["preoperatorio"] == "1", "orden": n,
            })


class Migration(migrations.Migration):
    dependencies = [("examenes", "0001_initial")]
    operations = [migrations.RunPython(cargar, migrations.RunPython.noop)]
