from django.db import migrations, models


class Migration(migrations.Migration):
    """El control deja de ser solo en meses: cantidad + unidad (días, semanas, meses, años), y cada
    tratamiento del plan guarda el suyo."""

    dependencies = [
        ("clinica", "0014_control_meses"),
    ]

    operations = [
        migrations.RenameField("prestacion", "control_meses", "control_cantidad"),
        migrations.AlterField(
            model_name="prestacion",
            name="control_cantidad",
            field=models.PositiveSmallIntegerField(
                blank=True, null=True, verbose_name="control a los",
                help_text="Al realizarlo, el paciente entra en la lista de Controles para llamarlo pasado este tiempo "
                          "(p. ej. limpieza: 6 meses). Vacío = no pide control.",
            ),
        ),
        migrations.AddField(
            model_name="prestacion",
            name="control_unidad",
            field=models.CharField(
                choices=[("dias", "días"), ("semanas", "semanas"), ("meses", "meses"), ("anios", "años")],
                default="meses", max_length=7, verbose_name="unidad",
            ),
        ),
        migrations.AddField(
            model_name="itemplan",
            name="control_cantidad",
            field=models.PositiveSmallIntegerField(
                blank=True, null=True, verbose_name="control a los",
                help_text="Al realizarlo, el paciente entra en Controles pasado este tiempo. 0 = sin control; "
                          "vacío (ítems anteriores) = lo que diga la lista de precios.",
            ),
        ),
        migrations.AddField(
            model_name="itemplan",
            name="control_unidad",
            field=models.CharField(
                choices=[("dias", "días"), ("semanas", "semanas"), ("meses", "meses"), ("anios", "años")],
                default="meses", max_length=7, verbose_name="unidad",
            ),
        ),
    ]
