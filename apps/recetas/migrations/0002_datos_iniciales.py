"""Carga una lista inicial de medicamentos frecuentes y de indicaciones por tratamiento (editables)."""

import csv
from pathlib import Path

from django.db import migrations

DATOS = Path(__file__).resolve().parent.parent / "datos"


def leer_indicaciones():
    texto = (DATOS / "indicaciones.txt").read_text(encoding="utf-8")
    for bloque in texto.split("## ")[1:]:
        nombre, _, cuerpo = bloque.partition("\n")
        yield nombre.strip(), cuerpo.strip()


def cargar(apps, schema_editor):
    Medicamento = apps.get_model("recetas", "Medicamento")
    Plantilla = apps.get_model("recetas", "PlantillaIndicaciones")
    with open(DATOS / "medicamentos.csv", encoding="utf-8") as f:
        for fila in csv.DictReader(f, delimiter=";"):
            Medicamento.objects.get_or_create(nombre=fila["nombre"], defaults={
                "presentacion": fila["presentacion"], "cantidad": int(fila["cantidad"]) if fila["cantidad"] else None,
                "indicacion": fila["indicacion"],
            })
    for nombre, cuerpo in leer_indicaciones():
        Plantilla.objects.get_or_create(nombre=nombre, defaults={"texto": cuerpo})


class Migration(migrations.Migration):
    dependencies = [("recetas", "0001_initial")]
    operations = [migrations.RunPython(cargar, migrations.RunPython.noop)]
