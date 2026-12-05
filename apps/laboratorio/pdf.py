"""Orden de laboratorio en PDF (media carta), con la marca de Palacios Iucci Dental Group.

Viaja con el trabajo: datos del laboratorio, odontólogo y paciente; trabajo,
material, color, dientes (con un esquema de la boca), lo que se envía,
instrucciones y la fecha y hora en que debe volver. No lleva el costo.
"""

from io import BytesIO

from django.conf import settings
from reportlab.lib import colors
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas
from reportlab.platypus import Paragraph

from apps.cuentas.formato import hora12
from apps.recetas.pdf import (
    GRIS, MARGEN, MEDIA_CARTA, MENTA, MENTA_SUAVE, PIZARRA, RECURSOS, TINTA, VERDE, _esc, _fuentes,
)

from .models import ADJUNTOS

DIAS = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]
MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre",
         "noviembre", "diciembre"]

PERMANENTES = ([18, 17, 16, 15, 14, 13, 12, 11, 21, 22, 23, 24, 25, 26, 27, 28],
               [48, 47, 46, 45, 44, 43, 42, 41, 31, 32, 33, 34, 35, 36, 37, 38])
TEMPORALES = ([55, 54, 53, 52, 51, 61, 62, 63, 64, 65], [85, 84, 83, 82, 81, 71, 72, 73, 74, 75])


def fecha_larga(f):
    return f"{DIAS[f.weekday()].capitalize()} {f.day} de {MESES[f.month - 1]} de {f.year}"


def _etiqueta(c, x, y, texto):
    c.setFillColor(GRIS)
    c.setFont("Nunito", 6.6)
    c._code.append("0.5 Tc")
    c.drawString(x, y, texto.upper())
    c._code.append("0 Tc")


def _caja(c, x, y_arriba, ancho, alto, relleno=MENTA_SUAVE):
    c.setFillColor(relleno)
    c.roundRect(x, y_arriba - alto, ancho, alto, 2 * mm, stroke=0, fill=1)


def _recortar(c, texto, fuente, tam, ancho):
    texto = str(texto or "")
    if c.stringWidth(texto, fuente, tam) <= ancho:
        return texto
    while texto and c.stringWidth(texto + "…", fuente, tam) > ancho:
        texto = texto[:-1]
    return texto.rstrip() + "…"


def _esquema(c, x, y, ancho, elegidos):
    """Dos filas de dientes (superior e inferior) con los elegidos resaltados. Devuelve el alto usado."""
    temporales = any(d >= 51 for d in elegidos)
    permanentes = any(d < 51 for d in elegidos) or not temporales
    filas = []
    if permanentes:
        filas += list(PERMANENTES)
    if temporales:
        filas += list(TEMPORALES)
    lado = min(6.2 * mm, ancho / 16 - 0.6 * mm)
    paso = lado + 0.6 * mm
    alto_total = 0
    for n, fila in enumerate(filas):
        total = len(fila) * paso + (1.6 * mm)
        x0 = x + (ancho - total) / 2
        yy = y - alto_total - lado
        for i, d in enumerate(fila):
            xx = x0 + i * paso + (1.6 * mm if i >= len(fila) // 2 else 0)
            marcado = d in elegidos
            c.setFillColor(VERDE if marcado else colors.white)
            c.setStrokeColor(VERDE if marcado else colors.HexColor("#c4cad3"))
            c.setLineWidth(0.6)
            c.roundRect(xx, yy, lado, lado, 1 * mm, stroke=1, fill=1)
            c.setFillColor(colors.white if marcado else GRIS)
            c.setFont("Poppins-Medium" if marcado else "Nunito", 6.4)
            c.drawCentredString(xx + lado / 2, yy + lado / 2 - 2.2, str(d))
        alto_total += paso + (1.8 * mm if n % 2 == 1 else 0)
        if n % 2 == 0:  # línea media entre arcada superior e inferior
            c.setStrokeColor(MENTA)
            c.setLineWidth(0.5)
            c.line(x0 + total / 2 - 0.3 * mm, yy - 0.3 * mm, x0 + total / 2 - 0.3 * mm, yy + lado)
    return alto_total


def generar(orden):
    _fuentes()
    salida = BytesIO()
    ancho, alto = MEDIA_CARTA
    c = canvas.Canvas(salida, pagesize=MEDIA_CARTA)
    c.setTitle(f"Orden de laboratorio {orden.numero} · {orden.paciente.nombre_completo}")
    c.setAuthor(settings.CONSULTORIO_NOMBRE)
    izq, der = MARGEN, ancho - MARGEN
    util = der - izq
    y = alto - MARGEN

    # Marca
    lado = 13 * mm
    c.drawImage(ImageReader(str(RECURSOS / "logo-pidg.png")), izq, y - lado, lado, lado, mask="auto")
    c.setFillColor(PIZARRA)
    c.setFont("Poppins", 12.5)
    c.drawString(izq + lado + 2.5 * mm, y - 6 * mm, "Palacios Iucci")
    c.setFillColor(VERDE)
    c.setFont("Poppins-Medium", 7.5)
    c._code.append("0.9 Tc")
    c.drawString(izq + lado + 2.6 * mm, y - 10.5 * mm, "DENTAL GROUP")
    c._code.append("0 Tc")
    c.setFillColor(GRIS)
    c.setFont("Nunito", 7.4)
    contacto = [x for x in (settings.CONSULTORIO_TELEFONO, settings.CONSULTORIO_DIRECCION) if x]
    for n, linea in enumerate(contacto[:2]):
        c.drawRightString(der, y - 4 * mm - n * 3.4 * mm, _recortar(c, linea, "Nunito", 7.4, util * 0.5))

    # Título
    y -= lado + 4 * mm
    c.setStrokeColor(MENTA)
    c.setLineWidth(1.6)
    c.line(izq, y, der, y)
    y -= 7.5 * mm
    c.setFillColor(PIZARRA)
    c.setFont("Poppins", 11)
    c._code.append("1.2 Tc")
    c.drawString(izq, y, "ORDEN DE LABORATORIO")
    c._code.append("0 Tc")
    c.setFont("Nunito", 8.5)
    c.setFillColor(GRIS)
    c.drawRightString(der, y, f"N.º {orden.numero}   ·   Fecha: {orden.fecha_orden:%d/%m/%Y}")

    # Laboratorio y odontólogo
    y -= 4 * mm
    medio = util / 2 - 1.5 * mm
    alto_caja = 15 * mm
    lab, odo = orden.laboratorio, orden.odontologo
    for i, (titulo, nombre, lineas) in enumerate((
        ("Laboratorio", lab.nombre, [lab.contacto, lab.telefono]),
        ("Odontólogo", odo.nombre_profesional, [" · ".join(x for x in (f"COV {odo.cov}" if odo.cov else "",
                                                                   odo.especialidad) if x)]),
    )):
        x = izq + i * (medio + 3 * mm)
        _caja(c, x, y, medio, alto_caja)
        _etiqueta(c, x + 3 * mm, y - 3.8 * mm, titulo)
        c.setFillColor(TINTA)
        c.setFont("Poppins-Medium", 9)
        c.drawString(x + 3 * mm, y - 8 * mm, _recortar(c, nombre, "Poppins-Medium", 9, medio - 6 * mm))
        c.setFont("Nunito", 7.4)
        c.setFillColor(GRIS)
        texto = " · ".join(x for x in lineas if x)
        c.drawString(x + 3 * mm, y - 11.8 * mm, _recortar(c, texto, "Nunito", 7.4, medio - 6 * mm))

    # Paciente
    y -= alto_caja + 2.5 * mm
    p = orden.paciente
    _caja(c, izq, y, util, 9.5 * mm)
    _etiqueta(c, izq + 3 * mm, y - 3.6 * mm, "Paciente")
    datos = [f"{p.edad} años" if p.edad is not None else "", p.get_sexo_display() if p.sexo else ""]
    c.setFillColor(TINTA)
    c.setFont("Nunito", 8)
    c.drawRightString(der - 3 * mm, y - 3.6 * mm, "   ·   ".join(x for x in datos if x))
    c.setFont("Poppins-Medium", 9.5)
    c.drawString(izq + 3 * mm, y - 7.8 * mm, p.nombre_completo[:60])

    # Trabajo, material y color
    y -= 9.5 * mm + 6 * mm
    _etiqueta(c, izq, y, "Trabajo")
    c.setFillColor(PIZARRA)
    c.setFont("Poppins", 12.5)
    c.drawString(izq, y - 5.5 * mm, _recortar(c, orden.trabajo, "Poppins", 12.5, util))
    y -= 11 * mm
    col = util / 3
    for i, (titulo, valor) in enumerate((("Material", orden.material), ("Color", orden.color),
                                         ("Dientes", orden.dientes or "No aplica"))):
        x = izq + i * col
        _etiqueta(c, x, y, titulo)
        c.setFillColor(TINTA)
        c.setFont("Poppins-Medium", 10)
        c.drawString(x, y - 4.6 * mm, _recortar(c, valor or "—", "Poppins-Medium", 10, col - 3 * mm))
    y -= 8 * mm

    # Esquema de dientes
    if orden.lista_dientes:
        y -= _esquema(c, izq, y, util, set(orden.lista_dientes)) + 2 * mm

    # Se envía
    y -= 3 * mm
    _etiqueta(c, izq, y, "Se envía")
    y -= 4.2 * mm
    marcados = set(orden.adjuntos or [])
    c.setFont("Nunito", 7.8)
    for i, (clave, nombre) in enumerate(ADJUNTOS):
        x = izq + (i % 2) * (util / 2)
        yy = y - (i // 2) * 4.3 * mm
        c.setStrokeColor(PIZARRA)
        c.setLineWidth(0.6)
        c.setFillColor(VERDE if clave in marcados else colors.white)
        c.rect(x, yy - 0.6 * mm, 2.8 * mm, 2.8 * mm, stroke=1, fill=1)
        if clave in marcados:
            c.setStrokeColor(colors.white)
            c.setLineWidth(0.9)
            c.line(x + 0.6 * mm, yy + 0.8 * mm, x + 1.2 * mm, yy + 0.1 * mm)
            c.line(x + 1.2 * mm, yy + 0.1 * mm, x + 2.3 * mm, yy + 1.8 * mm)
        c.setFillColor(TINTA)
        c.drawString(x + 4.2 * mm, yy, nombre)
    y -= ((len(ADJUNTOS) + 1) // 2) * 4.3 * mm + 2 * mm

    # Entrega (destacada) y firma: se dibujan desde abajo
    base_firma = MARGEN + 13 * mm
    alto_entrega = 13 * mm
    arriba_entrega = base_firma + 22 * mm + alto_entrega

    # Instrucciones: lo que quepa entre "Se envía" y la entrega, achicando la letra si hace falta
    if orden.instrucciones.strip():
        _etiqueta(c, izq, y, "Instrucciones")
        y -= 2 * mm
        disponible = y - arriba_entrega - 3 * mm
        texto = "<br/>".join(_esc(l) for l in orden.instrucciones.strip().splitlines())
        for tam in (9, 8.4, 7.8, 7.2, 6.6, 6):
            par = Paragraph(texto, ParagraphStyle("i", fontName="Nunito", fontSize=tam, leading=tam * 1.25,
                                                  textColor=TINTA))
            _, h = par.wrap(util, disponible)
            if h <= disponible:
                break
        par.drawOn(c, izq, y - h)

    _caja(c, izq, arriba_entrega, util, alto_entrega, relleno=colors.HexColor("#fdf3e1"))
    _etiqueta(c, izq + 3 * mm, arriba_entrega - 4 * mm, "Devolver al consultorio")
    c.setFillColor(PIZARRA)
    c.setFont("Poppins", 11)
    if orden.entrega_fecha:
        cuando = fecha_larga(orden.entrega_fecha)
        if orden.entrega_hora:
            cuando += f", {hora12(orden.entrega_hora)}"
    else:
        cuando = "Lo antes posible (avisar fecha al consultorio)"
    c.drawString(izq + 3 * mm, arriba_entrega - 9.6 * mm, _recortar(c, cuando, "Poppins", 11, util - 6 * mm))

    # Firma del odontólogo (la que guardó para los récipes)
    centro = der - 30 * mm
    if odo.firma_recipe:
        firma = ImageReader(BytesIO(bytes(odo.firma_recipe)))
        fa, fh = firma.getSize()
        esc = min(46 * mm / fa, 15 * mm / fh)
        c.drawImage(firma, centro - fa * esc / 2, base_firma + 1 * mm, fa * esc, fh * esc, mask="auto")
    c.setStrokeColor(PIZARRA)
    c.setLineWidth(0.6)
    c.line(centro - 28 * mm, base_firma, centro + 28 * mm, base_firma)
    c.setFillColor(TINTA)
    c.setFont("Poppins-Medium", 8)
    c.drawCentredString(centro, base_firma - 3.6 * mm, odo.nombre_profesional)
    c.setFont("Nunito", 7)
    c.setFillColor(GRIS)
    c.drawCentredString(centro, base_firma - 6.8 * mm, f"COV {odo.cov}" if odo.cov else "Firma y sello")
    # Recibido por el laboratorio
    izq_rec = izq + 2 * mm
    c.setStrokeColor(colors.HexColor("#c4cad3"))
    c.line(izq_rec, base_firma, izq_rec + 48 * mm, base_firma)
    c.drawString(izq_rec, base_firma - 3.6 * mm, "Recibido por el laboratorio (fecha)")

    # Pie
    c.setStrokeColor(MENTA)
    c.setLineWidth(0.8)
    c.line(izq, MARGEN + 2.5 * mm, der, MARGEN + 2.5 * mm)
    pie = " · ".join(x for x in (settings.CONSULTORIO_NOMBRE, settings.CONSULTORIO_TELEFONO,
                                 getattr(settings, "CONSULTORIO_INSTAGRAM", "")) if x)
    c.setFont("Nunito", 6.8)
    c.setFillColor(GRIS)
    c.drawCentredString((izq + der) / 2, MARGEN - 0.5 * mm, pie)

    if orden.anulado:
        c.saveState()
        c.setFillColor(colors.Color(0.75, 0.1, 0.1, alpha=0.18))
        c.setFont("Poppins", 46)
        c.translate(ancho / 2, alto / 2)
        c.rotate(35)
        c.drawCentredString(0, 0, "ANULADA")
        c.restoreState()

    c.showPage()
    c.save()
    return salida.getvalue()


def nombre_archivo(orden):
    from django.utils.text import slugify

    return f"orden-laboratorio-{orden.numero}-{slugify(orden.paciente.nombre_completo)}.pdf"
