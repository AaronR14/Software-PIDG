from django.core.management.base import BaseCommand, CommandError

from apps.caja import tasa_bcv


class Command(BaseCommand):
    help = "Descarga la tasa oficial EURO del BCV y la guarda (para un cron o el Programador de tareas)."

    def handle(self, *args, **opciones):
        try:
            tasa = tasa_bcv.actualizar()
        except tasa_bcv.ErrorTasa as e:
            raise CommandError(str(e))
        self.stdout.write(f"Tasa EURO BCV con fecha valor {tasa.fecha:%d/%m/%Y}: {tasa.euro} Bs ({tasa.get_origen_display()}).")
