from django.conf import settings


def consultorio(request):
    return {
        "CONSULTORIO_NOMBRE": settings.CONSULTORIO_NOMBRE,
        "CONSULTORIO_MONEDA": settings.CONSULTORIO_MONEDA,
    }
