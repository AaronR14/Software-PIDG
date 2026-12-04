from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from apps.cuentas.respaldo import ErrorRespaldo, hay_respaldo_de_hoy, respaldar


class Command(BaseCommand):
    help = "Respalda la base de datos y los archivos clínicos (programarlo a diario)."

    def add_arguments(self, parser):
        parser.add_argument("--si-falta", action="store_true", help="Solo si todavía no hay respaldo de hoy.")

    def handle(self, si_falta, **opts):
        if si_falta and hay_respaldo_de_hoy(settings.RESPALDOS_DIR):
            self.stdout.write("Ya hay respaldo de hoy.")
            return
        try:
            r = respaldar(
                settings.DATABASES["default"], settings.MEDIA_ROOT, settings.RESPALDOS_DIR,
                extra=settings.RESPALDO_EXTRA, conservar=settings.RESPALDOS_CONSERVAR,
            )
        except ErrorRespaldo as e:
            raise CommandError(str(e))
        self.stdout.write(self.style.SUCCESS(f"Respaldo listo: {r['archivo']}"))
        self.stdout.write(f"Archivos clínicos copiados: {r['archivos_copiados']}. Respaldos viejos borrados: {r['borrados']}.")
        if r["copia_extra"]:
            self.stdout.write(f"Copia extra: {r['copia_extra']}")
