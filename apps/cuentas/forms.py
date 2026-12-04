from django import forms
from django.contrib.auth.forms import UserCreationForm

from .models import Usuario


class PrimerUsuarioForm(UserCreationForm):
    class Meta:
        model = Usuario
        fields = ("username", "first_name", "last_name")
        labels = {"username": "Usuario", "first_name": "Nombre", "last_name": "Apellido"}
