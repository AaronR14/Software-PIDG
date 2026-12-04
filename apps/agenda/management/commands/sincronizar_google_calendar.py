from django.core.management.base import BaseCommand, CommandError

from apps.agenda import google_calendar


class Command(BaseCommand):
    help = "Copia a Google Calendar las citas de hoy en adelante que no están al día (o todas con --todas)."

    def add_arguments(self, parser):
        parser.add_argument("--todas", action="store_true", help="Reenviar todas las citas de hoy en adelante.")
        parser.add_argument("--probar", action="store_true", help="Solo comprobar la conexión.")

    def handle(self, *args, todas=False, probar=False, **opciones):
        try:
            google_calendar.probar_conexion()
        except google_calendar.ErrorGoogle as e:
            raise CommandError(str(e))
        if probar:
            self.stdout.write(self.style.SUCCESS("Conexión correcta."))
            return
        bien, mal = google_calendar.sincronizar_pendientes(todas=todas)
        self.stdout.write(f"{bien} citas copiadas, {mal} con error.")
        if mal:
            raise CommandError("Algunas citas no se pudieron copiar: revisa la página Google Calendar.")
