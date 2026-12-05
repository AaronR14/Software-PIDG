"""Carga el consentimiento informado genérico como primera plantilla (editable desde el programa)."""

from pathlib import Path

from django.db import migrations

TEXTO = Path(__file__).resolve().parent.parent / "datos" / "consentimiento_general.txt"
NOMBRE = "Tratamiento odontológico general"


def cargar(apps, schema_editor):
    Plantilla = apps.get_model("firmas", "PlantillaConsentimiento")
    if not Plantilla.objects.filter(nombre=NOMBRE).exists():
        Plantilla.objects.create(nombre=NOMBRE, texto=TEXTO.read_text(encoding="utf-8").strip())


class Migration(migrations.Migration):
    dependencies = [("firmas", "0001_initial")]
    operations = [migrations.RunPython(cargar, migrations.RunPython.noop)]
