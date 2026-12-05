"""Cada vez que se guarda una cita, se copia a Google Calendar (si está conectado)."""

from django.db import transaction
from django.db.models.signals import post_save
from django.dispatch import receiver

from . import google_calendar
from .models import Cita

# Cambios que no afectan al evento del calendario.
CAMPOS_SIN_EFECTO = {"recordatorio_enviado_en", "notas", "enviar_correo"}


@receiver(post_save, sender=Cita)
def copiar_a_google(sender, instance, update_fields=None, raw=False, **kwargs):
    if raw or not google_calendar.configurado():
        return  # cargando un respaldo, o Google Calendar no está conectado
    if update_fields and set(update_fields) <= CAMPOS_SIN_EFECTO:
        return
    # Después de confirmar en la base: si el guardado se revierte, Google no se entera.
    transaction.on_commit(lambda: google_calendar.sincronizar(instance))
