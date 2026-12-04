"""Carga la lista inicial de hallazgos (la que antes estaba fija en el código)."""

from django.db import migrations

INICIALES = [
    ("Caries", "caras", ""), ("Obturación de resina", "caras", ""), ("Obturación de amalgama", "caras", ""),
    ("Ionómero / provisional", "caras", ""), ("Sellante", "caras", "S"), ("Fractura", "caras", "Fx"),
    ("Desgaste / abfracción", "caras", ""), ("Corona", "circulo", "C"), ("Incrustación", "caras", "Inc"),
    ("Endodoncia", "texto", "TC"), ("Necesita endodoncia", "texto", "TC"), ("Perno / poste", "texto", "P"),
    ("Ausente", "x", ""), ("Extracción indicada", "x", ""), ("Resto radicular", "texto", "RR"),
    ("Implante", "texto", "Imp"), ("Póntico (prótesis fija)", "texto", "Pt"), ("Prótesis removible", "texto", "PR"),
    ("Movilidad", "texto", "M"), ("Diente en erupción", "texto", "E"), ("Retenido / incluido", "texto", "Ret"),
    ("Supernumerario", "texto", "Sn"), ("Bracket / ortodoncia", "texto", "Or"),
]


def cargar(apps, schema_editor):
    Hallazgo = apps.get_model("clinica", "HallazgoOdontograma")
    for i, (nombre, simbolo, abrev) in enumerate(INICIALES):
        Hallazgo.objects.get_or_create(nombre=nombre, defaults={"simbolo": simbolo, "abrev": abrev, "orden": i * 10})


class Migration(migrations.Migration):
    dependencies = [("clinica", "0008_hallazgos_odontograma")]
    operations = [migrations.RunPython(cargar, migrations.RunPython.noop)]
