"""Presupuesto del plan de tratamiento en PDF, en tres formatos.

- detallado: cada prestación con precio, descuento y total; subtotal por fase y total.
- total: las prestaciones sin precios, y solo el total a pagar.
- sin_montos: solo las prestaciones (sirve como plan de tratamiento para el paciente).

Se arma con ReportLab (Python puro, sin programas extra en el servidor).
"""

from decimal import Decimal
from io import BytesIO

from django.conf import settings
from django.utils import timezone
from reportlab.lib import colors
from reportlab.lib.enums import TA_RIGHT
from reportlab.lib.pagesizes import LETTER
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

FORMATOS = {
    "detallado": "Detallado",
    "total": "Solo total",
    "sin_montos": "Sin montos",
}

ACENTO = colors.HexColor("#3e4a5a")
GRIS = colors.HexColor("#6b7280")
BORDE = colors.HexColor("#d9dee5")
FONDO = colors.HexColor("#e9f7f2")


def dinero(valor):
    """1234.5 -> '1.234,50 USD' (formato venezolano)."""
    texto = f"{Decimal(valor):,.2f}".replace(",", "_").replace(".", ",").replace("_", ".")
    return f"{texto} {settings.CONSULTORIO_MONEDA}"


def _estilos():
    base = getSampleStyleSheet()
    return {
        "titulo": ParagraphStyle("titulo", parent=base["Title"], fontSize=16, alignment=0, spaceAfter=2,
                                 textColor=ACENTO),
        "sub": ParagraphStyle("sub", parent=base["Normal"], fontSize=9, textColor=GRIS),
        "normal": ParagraphStyle("normal", parent=base["Normal"], fontSize=9.5, leading=12),
        "celda": ParagraphStyle("celda", parent=base["Normal"], fontSize=9, leading=11),
        "fase": ParagraphStyle("fase", parent=base["Heading4"], fontSize=10.5, spaceBefore=8, spaceAfter=3),
        "derecha": ParagraphStyle("derecha", parent=base["Normal"], fontSize=10, alignment=TA_RIGHT),
        "total": ParagraphStyle("total", parent=base["Normal"], fontSize=12, alignment=TA_RIGHT,
                                fontName="Helvetica-Bold"),
    }


def _esc(texto):
    return (str(texto or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;"))


def _donde(item):
    if not item.diente:
        return "Boca completa"
    return f"{item.diente}" + (f" ({item.caras})" if item.caras else "")


def _tabla(filas, anchos, encabezado=True, numericas=()):
    t = Table(filas, colWidths=anchos, repeatRows=1 if encabezado else 0)
    estilo = [
        ("FONT", (0, 0), (-1, -1), "Helvetica", 9),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LINEBELOW", (0, 0), (-1, -1), 0.4, BORDE),
        ("TOPPADDING", (0, 0), (-1, -1), 3),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
    ]
    if encabezado:
        estilo += [("FONT", (0, 0), (-1, 0), "Helvetica-Bold", 8.5), ("TEXTCOLOR", (0, 0), (-1, 0), GRIS),
                   ("BACKGROUND", (0, 0), (-1, 0), FONDO)]
    for col in numericas:
        estilo.append(("ALIGN", (col, 0), (col, -1), "RIGHT"))
    t.setStyle(TableStyle(estilo))
    return t


def generar(plan, formato="detallado", comprimir=True):
    """Devuelve los bytes del PDF del presupuesto."""
    if formato not in FORMATOS:
        raise ValueError(f"Formato desconocido: {formato}")
    e = _estilos()
    paciente = plan.paciente
    hoy = timezone.localdate()
    con_montos = formato == "detallado"
    con_total = formato in ("detallado", "total")

    historia = [
        Paragraph(_esc(settings.CONSULTORIO_NOMBRE), e["titulo"]),
        Paragraph("Presupuesto de tratamiento" if con_total else "Plan de tratamiento", e["sub"]),
        Spacer(1, 4 * mm),
    ]
    datos = [
        ["Paciente", _esc(paciente.nombre_completo), "Fecha", hoy.strftime("%d/%m/%Y")],
        ["Cédula", _esc(paciente.cedula or "—"), "Odontólogo", _esc(plan.profesional or "—")],
        ["Plan", _esc(plan.nombre) + (" (alternativo)" if plan.tipo == "alternativo" else ""), "N.º", str(plan.pk)],
    ]
    t = Table([[Paragraph(f"<font color='#6b7280'>{a}</font>", e["celda"]), Paragraph(b, e["celda"]),
                Paragraph(f"<font color='#6b7280'>{c}</font>", e["celda"]), Paragraph(d, e["celda"])]
               for a, b, c, d in datos], colWidths=[22 * mm, 88 * mm, 24 * mm, 46 * mm])
    t.setStyle(TableStyle([("BOX", (0, 0), (-1, -1), 0.5, BORDE), ("TOPPADDING", (0, 0), (-1, -1), 2),
                           ("BOTTOMPADDING", (0, 0), (-1, -1), 2)]))
    historia += [t, Spacer(1, 3 * mm)]

    fases = plan.fases()
    if not fases:
        historia.append(Paragraph("El plan no tiene tratamientos.", e["normal"]))
    for fase, items, subtotal in fases:
        historia.append(Paragraph(f"Fase {fase}", e["fase"]))
        if con_montos:
            filas = [["Tratamiento", "Diente", "Cant.", "Precio", "Descuento", "Total"]]
            for i in items:
                filas.append([Paragraph(_esc(i.prestacion.nombre), e["celda"]), _donde(i), str(i.cantidad),
                              dinero(i.precio_unitario), dinero(i.descuento) if i.descuento else "—",
                              dinero(i.total_tratamiento)])
                if i.monto_materiales:
                    for m in i.materiales.vigentes():
                        filas.append([Paragraph(f"<font color='#6b7280'>Material: {_esc(m.descripcion)}</font>",
                                                e["celda"]), "", "", "", "", dinero(m.monto)])
            filas.append(["", "", "", "", "Subtotal fase", dinero(subtotal)])
            t = _tabla(filas, [62 * mm, 26 * mm, 12 * mm, 26 * mm, 26 * mm, 28 * mm], numericas=(2, 3, 4, 5))
            t.setStyle(TableStyle([("FONT", (4, -1), (-1, -1), "Helvetica-Bold", 9), ("LINEBELOW", (0, -1), (-1, -1), 0, colors.white)]))
        else:
            filas = [["Tratamiento", "Diente", "Cant."]]
            for i in items:
                filas.append([Paragraph(_esc(i.prestacion.nombre), e["celda"]), _donde(i), str(i.cantidad)])
            t = _tabla(filas, [120 * mm, 40 * mm, 20 * mm], numericas=(2,))
        historia.append(t)

    if con_total and fases:
        historia.append(Spacer(1, 4 * mm))
        filas = []
        if con_montos and plan.descuento_total:
            filas += [["Subtotal", dinero(plan.subtotal)], ["Descuento general", f"- {dinero(plan.descuento_total)}"]]
        elif not con_montos and (plan.descuento_total or plan.descuento_items):
            ahorro = plan.descuento_total + plan.descuento_items
            filas += [["Incluye descuentos por", dinero(ahorro)]]
        filas.append(["Total", dinero(plan.total)])
        t = Table(filas, colWidths=[140 * mm, 40 * mm])
        t.setStyle(TableStyle([
            ("ALIGN", (0, 0), (-1, -1), "RIGHT"), ("FONT", (0, 0), (-1, -1), "Helvetica", 10),
            ("FONT", (0, -1), (-1, -1), "Helvetica-Bold", 12), ("TEXTCOLOR", (0, -1), (-1, -1), ACENTO),
            ("LINEABOVE", (1, -1), (1, -1), 0.8, ACENTO),
        ]))
        historia.append(t)

    historia.append(Spacer(1, 6 * mm))
    if plan.notas:
        historia += [Paragraph("<b>Notas</b>", e["normal"]), Paragraph(_esc(plan.notas).replace("\n", "<br/>"), e["normal"]),
                     Spacer(1, 3 * mm)]
    if con_total:
        dias = settings.CONSULTORIO_VALIDEZ_PRESUPUESTO_DIAS
        historia.append(Paragraph(
            f"Presupuesto válido por {dias} días desde su emisión. Montos en {settings.CONSULTORIO_MONEDA}. "
            "El plan puede cambiar si durante el tratamiento aparecen hallazgos nuevos.", e["sub"]))
    firma = plan.firmas.vigentes().select_related("recogida_por").first() if plan.pk else None
    if firma and firma.documento_vigente():
        from apps.firmas.pdf import bloque_firma

        historia += [Spacer(1, 8 * mm), Paragraph(
            f"Plan aceptado por el paciente el {timezone.localtime(firma.firmado_en):%d/%m/%Y}.", e["sub"]),
            Spacer(1, 2 * mm), bloque_firma(firma, e)]
    else:
        historia.append(Spacer(1, 16 * mm))
        firmas = Table([["_" * 34, "_" * 34], ["Firma del paciente", "Firma del odontólogo"]], colWidths=[90 * mm, 90 * mm])
        firmas.setStyle(TableStyle([("ALIGN", (0, 0), (-1, -1), "CENTER"), ("FONT", (0, 1), (-1, 1), "Helvetica", 8.5),
                                    ("TEXTCOLOR", (0, 1), (-1, 1), GRIS)]))
        historia.append(firmas)

    salida = BytesIO()
    doc = SimpleDocTemplate(
        salida, pagesize=LETTER, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=16 * mm, bottomMargin=16 * mm,
        title=f"Presupuesto {plan.pk} · {paciente.nombre_completo}", author=settings.CONSULTORIO_NOMBRE,
        pageCompression=1 if comprimir else 0,
    )

    def pie(canvas, documento):
        canvas.saveState()
        canvas.setFont("Helvetica", 7.5)
        canvas.setFillColor(GRIS)
        canvas.drawString(18 * mm, 10 * mm, f"{settings.CONSULTORIO_NOMBRE} · {paciente.nombre_completo}")
        canvas.drawRightString(LETTER[0] - 18 * mm, 10 * mm, f"Página {documento.page}")
        canvas.restoreState()

    doc.build(historia, onFirstPage=pie, onLaterPages=pie)
    return salida.getvalue()
