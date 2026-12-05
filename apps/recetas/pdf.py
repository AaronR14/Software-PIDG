"""Récipe e indicaciones en PDF, con la marca de Palacios Iucci Dental Group.

Dos formas de imprimir:
- media_carta: dos páginas de media carta (récipe y luego indicaciones), para
  impresoras con papel de media carta.
- carta: una hoja carta horizontal con el récipe a la izquierda y las
  indicaciones a la derecha, para cortarla por la mitad (como el récipe
  tradicional venezolano).

Fuentes Poppins (títulos) y Nunito Sans (texto), las mismas del programa.
"""

from io import BytesIO
from pathlib import Path

from django.conf import settings
from reportlab.lib import colors
from reportlab.lib.pagesizes import LETTER, landscape
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    BaseDocTemplate, Frame, FrameBreak, KeepTogether, NextPageTemplate, PageBreak, PageTemplate, Paragraph, Spacer,
)

from .numeros import en_letras

RECURSOS = Path(__file__).resolve().parent / "recursos"
MEDIA_CARTA = (LETTER[1] / 2, LETTER[0])  # 5,5 × 8,5 pulgadas (139,7 × 215,9 mm)
FORMATOS = {"media_carta": "Media carta", "carta": "Hoja carta para cortar"}

PIZARRA = colors.HexColor("#3e4a5a")
MENTA = colors.HexColor("#b0e9d6")
MENTA_SUAVE = colors.HexColor("#e9f7f2")
VERDE = colors.HexColor("#2c6e62")
GRIS = colors.HexColor("#6b7280")
TINTA = colors.HexColor("#1b2430")

MARGEN = 10 * mm
ALTO_ENCABEZADO = 43 * mm  # marca + odontólogo + franja del título + paciente
ALTO_PIE = 29 * mm  # firma + datos del consultorio


def _fuentes():
    if "Nunito" in pdfmetrics.getRegisteredFontNames():
        return
    pdfmetrics.registerFont(TTFont("Nunito", RECURSOS / "NunitoSans-Regular.ttf"))
    pdfmetrics.registerFont(TTFont("Poppins", RECURSOS / "Poppins-SemiBold.ttf"))
    pdfmetrics.registerFont(TTFont("Poppins-Medium", RECURSOS / "Poppins-Medium.ttf"))


def _esc(texto):
    return str(texto or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _estilos(k=1.0):
    """Estilos del texto; k < 1 achica todo un poco para que cada parte quepa en su media carta."""
    return {
        "rp": ParagraphStyle("rp", fontName="Poppins", fontSize=17 * k, leading=19 * k, textColor=PIZARRA,
                             spaceAfter=2.5 * mm * k),
        "med": ParagraphStyle("med", fontName="Poppins-Medium", fontSize=10 * k, leading=12.5 * k, textColor=TINTA),
        "det": ParagraphStyle("det", fontName="Nunito", fontSize=9.2 * k, leading=11.5 * k, textColor=TINTA,
                              leftIndent=4.5 * mm, spaceAfter=2.4 * mm * k),
        "sub": ParagraphStyle("sub", fontName="Poppins", fontSize=9.5 * k, leading=12 * k, textColor=VERDE,
                              spaceBefore=1.5 * mm * k, spaceAfter=1.5 * mm * k),
        "texto": ParagraphStyle("texto", fontName="Nunito", fontSize=8.8 * k, leading=10.8 * k, textColor=TINTA,
                                spaceAfter=1 * mm * k),
        "vineta": ParagraphStyle("vineta", fontName="Nunito", fontSize=8.8 * k, leading=10.8 * k, textColor=TINTA,
                                 leftIndent=4 * mm, bulletIndent=0.5 * mm, spaceAfter=1 * mm * k),
    }


def _contenido_recipe(recipe, e):
    salida = [Paragraph("Rp/", e["rp"])]
    for n, item in enumerate(recipe.items_ordenados, 1):
        cantidad = f"{item.cantidad} ({en_letras(item.cantidad)})"
        detalle = " · ".join(x for x in (_esc(item.presentacion).capitalize(), f"Cantidad: {cantidad}") if x)
        salida.append(KeepTogether([Paragraph(f"{n}. {_esc(item.medicamento)}", e["med"]),
                                    Paragraph(detalle, e["det"])]))
    return salida


def _contenido_indicaciones(recipe, e):
    salida = []
    items = list(recipe.items_ordenados)
    if items:
        salida.append(Paragraph("Medicamentos", e["sub"]))
        for n, item in enumerate(items, 1):
            salida.append(KeepTogether([Paragraph(f"{n}. {_esc(item.medicamento)}", e["med"]),
                                        Paragraph(_esc(item.indicacion), e["det"])]))
    if recipe.indicaciones.strip():
        titulo = f"Cuidados después de: {recipe.titulo_indicaciones}" if recipe.titulo_indicaciones else "Indicaciones"
        salida.append(Paragraph(_esc(titulo), e["sub"]))
        for linea in recipe.indicaciones.splitlines():
            linea = linea.strip()
            if not linea:
                continue
            if linea[0] in "-•*":
                salida.append(Paragraph(_esc(linea[1:].strip()), e["vineta"], bulletText="•"))
            else:
                salida.append(Paragraph(_esc(linea), e["texto"]))
    return salida


class _Dibujante:
    """Dibuja encabezado y pie de cada media página (marca, odontólogo, paciente, firma, consultorio)."""

    def __init__(self, recipe):
        self.r = recipe
        self.p = recipe.paciente
        self.d = recipe.datos_profesional or {}
        self.logo = ImageReader(str(RECURSOS / "logo-pidg.png"))
        self.firma = ImageReader(BytesIO(bytes(recipe.firma_profesional))) if recipe.firma_profesional else None

    def media(self, c, x0, titulo):
        """Dibuja una media carta cuyo borde izquierdo está en x0."""
        ancho, alto = MEDIA_CARTA
        izq, der = x0 + MARGEN, x0 + ancho - MARGEN
        arriba = alto - MARGEN
        c.saveState()

        # Marca
        lado = 13 * mm
        c.drawImage(self.logo, izq, arriba - lado, lado, lado, mask="auto")
        c.setFillColor(PIZARRA)
        c.setFont("Poppins", 12.5)
        c.drawString(izq + lado + 2.5 * mm, arriba - 6 * mm, "Palacios Iucci")
        c.setFillColor(VERDE)
        c.setFont("Poppins-Medium", 7.5)
        c._code.append("0.9 Tc")  # espaciado entre letras
        c.drawString(izq + lado + 2.6 * mm, arriba - 10.5 * mm, "DENTAL GROUP")
        c._code.append("0 Tc")

        # Odontólogo: nombre, especialidad, cédula y registros (cada uno en su línea)
        c.setFillColor(TINTA)
        c.setFont("Poppins-Medium", 9)
        c.drawRightString(der, arriba - 3.5 * mm, self.d.get("nombre") or str(self.r.profesional))
        c.setFont("Nunito", 7.6)
        c.setFillColor(GRIS)
        lineas = [self.d.get("especialidad"), f"C.I. {self.d['cedula']}" if self.d.get("cedula") else "",
                  " · ".join(x for x in (f"COV {self.d['cov']}" if self.d.get("cov") else "",
                                         f"MPPS {self.d['mpps']}" if self.d.get("mpps") else "") if x)]
        y = arriba - 7.4 * mm
        for linea in (x for x in lineas if x):
            c.drawRightString(der, y, linea)
            y -= 3.2 * mm

        # Franja con el título y el número
        y = arriba - lado - 4 * mm
        c.setStrokeColor(MENTA)
        c.setLineWidth(1.6)
        c.line(izq, y, der, y)
        y -= 7.5 * mm
        c.setFillColor(PIZARRA)
        c.setFont("Poppins", 11)
        c._code.append("1.2 Tc")
        c.drawString(izq, y, titulo.upper())
        c._code.append("0 Tc")
        c.setFont("Nunito", 8.5)
        c.setFillColor(GRIS)
        c.drawRightString(der, y, f"N.º {self.r.pk:06d}   ·   Fecha: {self.r.fecha:%d/%m/%Y}")

        # Paciente
        y -= 4 * mm
        alto_caja = 9.5 * mm
        c.setFillColor(MENTA_SUAVE)
        c.roundRect(izq, y - alto_caja, der - izq, alto_caja, 2 * mm, stroke=0, fill=1)
        c.setFillColor(GRIS)
        c.setFont("Nunito", 7)
        c.drawString(izq + 3 * mm, y - 3.6 * mm, "PACIENTE")
        datos = [f"C.I. {self.p.cedula}" if self.p.cedula else "", f"{self.p.edad} años" if self.p.edad is not None else ""]
        c.setFillColor(TINTA)
        c.setFont("Nunito", 8)
        c.drawRightString(der - 3 * mm, y - 3.6 * mm, "   ·   ".join(x for x in datos if x))
        c.setFont("Poppins-Medium", 9.5)
        c.drawString(izq + 3 * mm, y - 7.8 * mm, self.p.nombre_completo[:52])

        # Firma del odontólogo
        base = MARGEN + 13 * mm
        centro = der - 30 * mm
        if self.firma:
            fa, fh = self.firma.getSize()
            esc = min(46 * mm / fa, 15 * mm / fh)
            c.drawImage(self.firma, centro - fa * esc / 2, base + 1 * mm, fa * esc, fh * esc, mask="auto")
        c.setStrokeColor(PIZARRA)
        c.setLineWidth(0.6)
        c.line(centro - 28 * mm, base, centro + 28 * mm, base)
        c.setFillColor(TINTA)
        c.setFont("Poppins-Medium", 8)
        c.drawCentredString(centro, base - 3.6 * mm, self.d.get("nombre") or str(self.r.profesional))
        c.setFont("Nunito", 7)
        c.setFillColor(GRIS)
        registros = " · ".join(x for x in (f"COV {self.d['cov']}" if self.d.get("cov") else "",
                                           f"MPPS {self.d['mpps']}" if self.d.get("mpps") else "") if x)
        c.drawCentredString(centro, base - 6.8 * mm, registros or "Firma y sello")

        # Datos del consultorio
        c.setStrokeColor(MENTA)
        c.setLineWidth(0.8)
        c.line(izq, MARGEN + 2.5 * mm, der, MARGEN + 2.5 * mm)
        pie = " · ".join(x for x in (settings.CONSULTORIO_DIRECCION, settings.CONSULTORIO_TELEFONO,
                                     getattr(settings, "CONSULTORIO_INSTAGRAM", "")) if x)
        c.setFont("Nunito", 6.8)
        c.setFillColor(GRIS)
        c.drawCentredString((izq + der) / 2, MARGEN - 0.5 * mm, pie or settings.CONSULTORIO_NOMBRE)

        if self.r.anulado:
            c.setFillColor(colors.Color(0.75, 0.1, 0.1, alpha=0.18))
            c.setFont("Poppins", 46)
            c.translate((izq + der) / 2, alto / 2)
            c.rotate(35)
            c.drawCentredString(0, 0, "ANULADO")
        c.restoreState()


def _marco(x0, nombre):
    ancho, alto = MEDIA_CARTA
    return Frame(x0 + MARGEN, MARGEN + ALTO_PIE, ancho - 2 * MARGEN, alto - 2 * MARGEN - ALTO_ENCABEZADO - ALTO_PIE,
                 id=nombre, leftPadding=0, rightPadding=0, topPadding=0, bottomPadding=0)


ESCALAS = (1.0, 0.93, 0.86, 0.8, 0.74)


def generar(recipe, formato="media_carta"):
    """Bytes del PDF del récipe. Si unas indicaciones largas no caben, achica la letra (hasta cierto punto)."""
    if formato not in FORMATOS:
        raise ValueError(f"Formato desconocido: {formato}")
    _fuentes()
    tiene_items = recipe.items.exists()
    paginas_ideales = 1 if formato == "carta" or not tiene_items else 2
    for k in ESCALAS:
        contenido, paginas = _construir(recipe, formato, k, tiene_items)
        if paginas <= paginas_ideales:
            break
    return contenido  # si ni así cabe, sigue en otra página con el mismo encabezado y firma


def _construir(recipe, formato, k, tiene_items):
    e = _estilos(k)
    dib = _Dibujante(recipe)
    recipe_flow = _contenido_recipe(recipe, e) if tiene_items else []
    indic_flow = _contenido_indicaciones(recipe, e)
    salida = BytesIO()
    datos = {"title": f"Récipe {recipe.pk} · {recipe.paciente.nombre_completo}",
             "author": settings.CONSULTORIO_NOMBRE, "leftMargin": 0, "rightMargin": 0, "topMargin": 0,
             "bottomMargin": 0}
    titulo_ind = "Indicaciones"

    if formato == "carta":
        hoja = landscape(LETTER)
        mitad = MEDIA_CARTA[0]
        titulos = ("Récipe", titulo_ind) if tiene_items else (titulo_ind, None)

        def pagina(c, doc):
            dib.media(c, 0, titulos[0])
            if titulos[1]:
                dib.media(c, mitad, titulos[1])
            # Línea punteada para cortar
            c.saveState()
            c.setStrokeColor(colors.HexColor("#c4cad3"))
            c.setDash(2, 3)
            c.setLineWidth(0.4)
            c.line(mitad, 6 * mm, mitad, hoja[1] - 6 * mm)
            c.restoreState()

        doc = BaseDocTemplate(salida, pagesize=hoja, **datos)
        doc.addPageTemplates([PageTemplate("hoja", [_marco(0, "izq"), _marco(mitad, "der")], onPage=pagina)])
        historia = (recipe_flow + [FrameBreak()] + indic_flow) if tiene_items else indic_flow
    else:
        doc = BaseDocTemplate(salida, pagesize=MEDIA_CARTA, **datos)
        plantillas = [PageTemplate("indicaciones", [_marco(0, "i")], onPage=lambda c, d: dib.media(c, 0, titulo_ind))]
        historia = indic_flow
        if tiene_items:  # la primera plantilla es la de la primera página
            plantillas.insert(0, PageTemplate("recipe", [_marco(0, "r")], onPage=lambda c, d: dib.media(c, 0, "Récipe")))
            historia = recipe_flow + [NextPageTemplate("indicaciones"), PageBreak()] + indic_flow
        doc.addPageTemplates(plantillas)
    if not historia:
        historia = [Spacer(1, 1)]
    doc.build(historia)
    return salida.getvalue(), doc.page


def nombre_archivo(recipe, formato):
    from django.utils.text import slugify

    return f"recipe-{recipe.pk}-{slugify(recipe.paciente.nombre_completo)}" + ("-carta" if formato == "carta" else "") + ".pdf"
