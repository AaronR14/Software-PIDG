"""Orden de exámenes de laboratorio en PDF (media carta), con el mismo encabezado,
firma y pie que los récipes."""

from io import BytesIO

from django.conf import settings
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import BaseDocTemplate, KeepTogether, PageTemplate, Paragraph, Spacer

from apps.recetas.pdf import MEDIA_CARTA, TINTA, VERDE, _Dibujante, _esc, _fuentes, _marco

ESCALAS = (1.0, 0.92, 0.84, 0.76)


def _estilos(k):
    return {
        "sub": ParagraphStyle("sub", fontName="Poppins", fontSize=9.5 * k, leading=12 * k, textColor=VERDE,
                              spaceBefore=1.8 * mm * k, spaceAfter=0.8 * mm * k),
        "item": ParagraphStyle("item", fontName="Nunito", fontSize=9.4 * k, leading=12 * k, textColor=TINTA,
                               leftIndent=5 * mm, bulletIndent=0.5 * mm),
        "texto": ParagraphStyle("texto", fontName="Nunito", fontSize=8.8 * k, leading=11 * k, textColor=TINTA),
    }


def _contenido(orden, e):
    salida = []
    if orden.motivo:
        salida += [Paragraph(f"<font name='Poppins-Medium'>Motivo:</font> {_esc(orden.motivo)}", e["texto"]),
                   Spacer(1, 1.5 * mm)]
    for categoria, nombres in orden.por_categoria():
        bloque = [Paragraph(_esc(categoria), e["sub"])]
        bloque += [Paragraph(_esc(n), e["item"], bulletText="•") for n in nombres]
        salida.append(KeepTogether(bloque))
    if orden.indicaciones.strip():
        salida += [Paragraph("Indicaciones", e["sub"])]
        salida += [Paragraph(_esc(l), e["texto"]) for l in orden.indicaciones.splitlines() if l.strip()]
    return salida


def _construir(orden, k):
    e = _estilos(k)
    e["item"].bulletFontName = "Nunito"
    dib = _Dibujante(orden)
    salida = BytesIO()
    doc = BaseDocTemplate(salida, pagesize=MEDIA_CARTA, title=f"Exámenes {orden.pk} · {orden.paciente.nombre_completo}",
                          author=settings.CONSULTORIO_NOMBRE, leftMargin=0, rightMargin=0, topMargin=0, bottomMargin=0)
    doc.addPageTemplates([PageTemplate("p", [_marco(0, "p")],
                                       onPage=lambda c, d: dib.media(c, 0, "Orden de exámenes"))])
    doc.build(_contenido(orden, e) or [Spacer(1, 1)])
    return salida.getvalue(), doc.page


def generar(orden):
    _fuentes()
    for k in ESCALAS:
        contenido, paginas = _construir(orden, k)
        if paginas <= 1:
            break
    return contenido


def nombre_archivo(orden):
    from django.utils.text import slugify

    return f"examenes-{orden.pk}-{slugify(orden.paciente.nombre_completo)}.pdf"
