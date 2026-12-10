from django.db import migrations

CATEGORIAS = [
    "Alquiler y condominio",
    "Servicios (luz, agua, internet, teléfono)",
    "Sueldos y honorarios",
    "Materiales e insumos",
    "Técnico dental",
    "Equipos y mantenimiento",
    "Limpieza y oficina",
    "Impuestos y trámites",
    "Publicidad",
    "Otros",
]


def crear(apps, schema_editor):
    Categoria = apps.get_model("gastos", "CategoriaGasto")
    for nombre in CATEGORIAS:
        Categoria.objects.get_or_create(nombre=nombre)


class Migration(migrations.Migration):
    dependencies = [("gastos", "0001_initial")]
    operations = [migrations.RunPython(crear, migrations.RunPython.noop)]
