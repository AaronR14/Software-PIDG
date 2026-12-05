"""Cuando cambia una cita que viene de un control, el control la sigue (ver servicios.seguir_cita)."""

from django.db.models.signals import post_save
from django.dispatch import receiver

from apps.agenda.models import Cita

from .servicios import seguir_cita


@receiver(post_save, sender=Cita)
def seguir_la_cita(sender, instance, raw=False, created=False, **kwargs):
    if raw or created:
        return
    seguir_cita(instance)
