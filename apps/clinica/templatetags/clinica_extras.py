from django import template

register = template.Library()


@register.filter
def get_item(diccionario, clave):
    """{{ fila|get_item:"nombre" }}: valor de un diccionario por clave (o "")."""
    if isinstance(diccionario, dict):
        return diccionario.get(clave, "")
    return ""
