"""PDF de un documento firmado (consentimiento o tratamiento realizado) y bloque de firma reutilizable."""

from io import BytesIO

from django.conf import settings
from django.utils import timezone
from reportlab.lib.pagesizes import LETTER
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader
from reportlab.platypus import Image, KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from apps.cuentas.formato import hora12
from apps.clinica.presupuesto import ACENTO, BORDE, GRIS, _esc, _estilos

from .documentos import texto_de, titulo_de
from .models import TipoDocumento


def bloque_firma(firma, estilos=None):
    """Imagen de la firma con sus datos de verificación, lista para poner en cualquier PDF de ReportLab."""
    e = estilos or _estilos()
    lector = ImageReader(BytesIO(bytes(firma.imagen)))
    ancho, alto = lector.getSize()
    escala = min(70 * mm / ancho, 26 * mm / alto)
    dibujo = Image(BytesIO(bytes(firma.imagen)), width=ancho * escala, height=alto * escala)
    cuando = timezone.localtime(firma.firmado_en)
    calidad = "" if firma.calidad == "paciente" else f" ({firma.get_calidad_display().lower()})"
    datos = (
        f"<b>{_esc(firma.firmante)}</b>{_esc(calidad)}"
        + (f" · C.I. {_esc(firma.cedula_firmante)}" if firma.cedula_firmante else "")
        + f"<br/>Firmado el {cuando:%d/%m/%Y} a las {hora12(cuando)}"
        + f"<br/>Recogida por {_esc(firma.recogida_por)} · {_esc(firma.get_medio_display())}"
        + f"<br/><font size='6.5'>Huella del documento (SHA-256): {firma.hash_documento}</font>"
    )
    t = Table([[dibujo, Paragraph(datos, e["sub"])]], colWidths=[76 * mm, 104 * mm])
    t.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "BOTTOM"), ("LINEBELOW", (0, 0), (0, 0), 0.6, ACENTO),
        ("BOX", (0, 0), (-1, -1), 0.4, BORDE), ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]))
    return KeepTogether([Paragraph("<b>Firma</b>", e["normal"]), Spacer(1, 1.5 * mm), t])


def generar(tipo, obj, firma=None):
    """PDF con el texto que se firma y, si existe, la firma. Si no hay firma, deja la línea para firmar a mano."""
    e = _estilos()
    paciente = obj.paciente
    texto = firma.documento if firma else texto_de(tipo, obj)
    lineas = texto.split("\n")
    historia = [Paragraph(_esc(settings.CONSULTORIO_NOMBRE), e["titulo"]),
                Paragraph(_esc(lineas[1]), e["sub"]), Spacer(1, 4 * mm)]
    parrafos = [Paragraph(_esc(linea) or "&nbsp;", e["normal"]) for linea in lineas[2:]]
    # Las últimas líneas (fecha, declaración) van en la misma página que la firma.
    cola = parrafos[-3:]
    historia += parrafos[:-3]
    if firma:
        historia.append(KeepTogether(cola + [Spacer(1, 6 * mm), bloque_firma(firma, e)]))
        if not firma.documento_vigente():
            historia.append(Paragraph("Nota: el documento cambió después de esta firma.", e["sub"]))
    else:
        t = Table([["_" * 34, "_" * 34], ["Firma del paciente o representante", "Firma del odontólogo"]],
                  colWidths=[90 * mm, 90 * mm])
        t.setStyle(TableStyle([("ALIGN", (0, 0), (-1, -1), "CENTER"), ("FONT", (0, 1), (-1, 1), "Helvetica", 8.5),
                               ("TEXTCOLOR", (0, 1), (-1, 1), GRIS)]))
        historia.append(KeepTogether(cola + [Spacer(1, 18 * mm), t]))

    salida = BytesIO()
    doc = SimpleDocTemplate(salida, pagesize=LETTER, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=16 * mm,
                            bottomMargin=16 * mm, title=f"{titulo_de(tipo, obj)} · {paciente.nombre_completo}",
                            author=settings.CONSULTORIO_NOMBRE)

    def pie(canvas, documento):
        canvas.saveState()
        canvas.setFont("Helvetica", 7.5)
        canvas.setFillColor(GRIS)
        canvas.drawString(18 * mm, 10 * mm, f"{settings.CONSULTORIO_NOMBRE} · {paciente.nombre_completo}")
        canvas.drawRightString(LETTER[0] - 18 * mm, 10 * mm, f"Página {documento.page}")
        canvas.restoreState()

    doc.build(historia, onFirstPage=pie, onLaterPages=pie)
    return salida.getvalue()


NOMBRES_PDF = {TipoDocumento.CONSENTIMIENTO: "consentimiento", TipoDocumento.EVOLUCION: "tratamiento-realizado",
               TipoDocumento.PLAN: "plan"}
