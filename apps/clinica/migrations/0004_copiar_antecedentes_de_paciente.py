"""Pasa los antecedentes que estaban en Paciente a la primera versión de Antecedentes."""

from django.db import migrations


def copiar(apps, schema_editor):
    Paciente = apps.get_model("pacientes", "Paciente")
    Antecedentes = apps.get_model("clinica", "Antecedentes")
    for p in Paciente.objects.all():
        datos = {}
        if p.antecedentes_medicos.strip():
            datos["otros_antecedentes"] = p.antecedentes_medicos.strip()
        if p.alergias.strip():
            datos["alergias"] = p.alergias.strip()
        if p.medicamentos.strip():
            datos["medicamentos"] = p.medicamentos.strip()
        if datos:
            Antecedentes.objects.create(paciente=p, datos=datos, creado_por=p.creado_por)


class Migration(migrations.Migration):
    dependencies = [
        ("clinica", "0003_ficha_antecedentes_examen"),
        ("pacientes", "0001_initial"),
    ]

    operations = [migrations.RunPython(copiar, migrations.RunPython.noop)]
