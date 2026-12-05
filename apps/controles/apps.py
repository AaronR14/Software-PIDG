from django.apps import AppConfig


class ControlesConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.controles"
    verbose_name = "Controles (recall)"

    def ready(self):
        from . import signals  # noqa: F401
