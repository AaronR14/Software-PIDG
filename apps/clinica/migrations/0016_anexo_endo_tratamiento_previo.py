"""Anexo de endodoncia: «Iniciado (acceso o pulpectomía)» pasa a llamarse «Iniciado».

Las opciones se guardan con su texto, así que los anexos ya anotados se actualizan
para que el formulario los siga reconociendo al «Actualizar».
"""

from django.db import migrations

VIEJO = "Iniciado (acceso o pulpectomía)"
NUEVO = "Iniciado"


def renombrar(apps, schema_editor, de, a):
    Anexo = apps.get_model("clinica", "Anexo")
    for anexo in Anexo.objects.filter(tipo="endodoncia"):
        if (anexo.datos or {}).get("tratamiento_previo") == de:
            anexo.datos["tratamiento_previo"] = a
            anexo.save(update_fields=["datos"])


class Migration(migrations.Migration):
    dependencies = [("clinica", "0015_control_tiempo")]

    operations = [
        migrations.RunPython(
            lambda apps, se: renombrar(apps, se, VIEJO, NUEVO),
            lambda apps, se: renombrar(apps, se, NUEVO, VIEJO),
        ),
    ]
