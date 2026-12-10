from django.core.management.base import BaseCommand

from apps.agenda import correo
from apps.avisos import servicios


class Command(BaseCommand):
    help = ("Envía los avisos del día: recordatorios de cita de mañana y lista de controles "
            "(para un cron o el Programador de tareas; el programa ya los envía solo).")

    def add_arguments(self, parser):
        parser.add_argument("--ya", action="store_true", help="No esperar a la hora fijada en el menú Correo.")

    def handle(self, *args, **opciones):
        if not correo.configurado():
            self.stdout.write("El correo no está configurado (CORREO_USUARIO y CORREO_CLAVE): no se envía nada.")
            return
        config = servicios.ConfigAvisos.actual()
        if not opciones["ya"] and not servicios.es_hora(config):
            self.stdout.write(f"Todavía no son las {config.hora}:00. Usa --ya para enviar de todas formas.")
            return
        if config.recordar_citas:
            enviados, fallidos = servicios.enviar_recordatorios()
            self.stdout.write(f"Recordatorios de cita enviados: {enviados}" + (f" (fallaron {fallidos})" if fallidos else ""))
        else:
            self.stdout.write("Recordatorios de cita apagados en el menú Correo.")
        try:
            aviso = servicios.enviar_controles()
        except Exception as e:
            self.stdout.write(f"La lista de controles no salió: {e}")
        else:
            self.stdout.write(f"Lista de controles enviada a {aviso.destino}." if aviso
                              else "Lista de controles: no tocaba (sin destino, sin controles o ya salió hoy).")
