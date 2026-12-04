from getpass import getpass

from django.core.management.base import BaseCommand, CommandError

from apps.cuentas.models import Rol, Usuario


class Command(BaseCommand):
    help = "Crea un usuario del consultorio con su rol (odontologo o recepcion)."

    def add_arguments(self, parser):
        parser.add_argument("username")
        parser.add_argument("--rol", choices=Rol.values, required=True)
        parser.add_argument("--nombre", default="")
        parser.add_argument("--apellido", default="")
        parser.add_argument("--admin", action="store_true", help="Da acceso al panel de administración.")

    def handle(self, username, rol, nombre, apellido, admin, **opts):
        if Usuario.objects.filter(username=username).exists():
            raise CommandError(f"Ya existe el usuario {username}.")
        clave = getpass("Contraseña: ")
        if clave != getpass("Repite la contraseña: "):
            raise CommandError("Las contraseñas no coinciden.")
        u = Usuario(username=username, rol=rol, first_name=nombre, last_name=apellido)
        if admin:
            u.is_staff = True
            u.is_superuser = True
        u.set_password(clave)
        u.full_clean()
        u.save()
        self.stdout.write(self.style.SUCCESS(f"Usuario {username} creado como {u.get_rol_display()}."))
