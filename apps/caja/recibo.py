"""Recibo de pago en PDF, en media carta. No es factura fiscal."""

from decimal import Decimal
from io import BytesIO

from django.conf import settings
from django.utils import timezone
from reportlab.lib import colors
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from apps.clinica.presupuesto import BORDE, GRIS, _esc, _estilos, dinero
from apps.cuentas.formato import fecha_hora

MEDIA_CARTA = (215.9 * mm, 139.7 * mm)


def bolivares(valor):
    texto = f"{Decimal(valor):,.2f}".replace(",", "_").replace(".", ",").replace("_", ".")
    return f"Bs {texto}"


def tasa(valor):
    texto = f"{Decimal(valor).normalize():f}".replace(".", ",")
    return f"{texto} Bs/USD"


def generar(pago, comprimir=True):
    from apps.pacientes.models import Paciente

    e = _estilos()
    paciente = pago.paciente
    saldo = Paciente.objects.get(pk=paciente.pk).saldo()
    fecha = timezone.localtime(pago.fecha)

    encabezado = Table([[
        Paragraph(_esc(settings.CONSULTORIO_NOMBRE), e["titulo"]),
        Paragraph(f"<b>Recibo N.º {pago.numero}</b><br/>{fecha_hora(fecha)}", e["derecha"]),
    ]], colWidths=[120 * mm, 60 * mm])
    encabezado.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP")]))
    historia = [encabezado, Paragraph("Recibo de pago", e["sub"]), Spacer(1, 4 * mm)]

    filas = [
        ("Recibimos de", paciente.nombre_completo + (f" · C.I. {paciente.cedula}" if paciente.cedula else "")),
        ("La cantidad de", dinero(pago.monto)),
        ("Medio de pago", pago.get_medio_display() + (f" · ref. {pago.referencia}" if pago.referencia else "")),
    ]
    if pago.monto_bs:
        filas.append(("Pagado en bolívares", f"{bolivares(pago.monto_bs)} a {tasa(pago.tasa)}"))
    from . import aplicaciones

    pagados = aplicaciones.aplicaciones_de_recibo(pago)
    sobra = aplicaciones.sin_aplicar(pago)
    if pagados:
        filas.append(("Concepto", "Pago de tratamientos (detalle abajo)"))
    else:
        filas.append(("Concepto", f"Abono al plan «{pago.plan.nombre}»" if pago.plan_id else
                      "Abono a la cuenta del paciente (saldo a favor)"))
    if pagados and sobra > 0 and not pago.anulado:
        filas.append(("Queda a favor", f"{dinero(sobra)} de este pago, para próximos tratamientos"))
    if pago.odontologo_id:
        filas.append(("Odontólogo", str(pago.odontologo)))
    if pago.notas:
        filas.append(("Notas", pago.notas))
    filas.append(("Saldo de la cuenta", dinero(saldo) if saldo > 0 else
                  ("Al día" if saldo == 0 else f"{dinero(-saldo)} a favor")))
    filas = [(a, f"<b>{_esc(b)}</b>" if a == "La cantidad de" else _esc(b)) for a, b in filas]
    t = Table([[Paragraph(f"<font color='#6b7280'>{a}</font>", e["celda"]),
                Paragraph(b, e["normal"])]
               for a, b in filas], colWidths=[42 * mm, 138 * mm])
    t.setStyle(TableStyle([("BOX", (0, 0), (-1, -1), 0.5, BORDE), ("LINEBELOW", (0, 0), (-1, -2), 0.3, BORDE),
                           ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
                           ("VALIGN", (0, 0), (-1, -1), "MIDDLE")]))
    historia += [t]
    if pagados:
        cab = ["Tratamiento", "Diente", "Total", "Pagado ahora", "Estado"]
        datos = [[Paragraph(f"<b>{c}</b>", e["celda"]) for c in cab]]
        for f in pagados:
            i = f["item"]
            nombre = _esc(i.prestacion.nombre)
            if i.monto_materiales:
                nombre += (f"<br/><font size='7' color='#6b7280'>incluye {dinero(i.monto_materiales)} de casa dental"
                           f"{' · pagado' if i.materiales_pagados else ''}</font>")
            ahora = dinero(f["aplicado"])
            if f["saldo"]:
                ahora += f"<br/><font size='7' color='#6b7280'>{dinero(f['saldo'])} de saldo a favor</font>"
            estado = {"pagado": "Pagado", "abonado": f"Abonado · faltan {dinero(i.por_pagar)}"}.get(
                i.estado_pago, "Sin pagar")
            datos.append([Paragraph(nombre, e["celda"]),
                          Paragraph(f"{i.diente}{i.caras}" if i.diente else "Boca", e["celda"]),
                          Paragraph(dinero(i.total), e["celda"]), Paragraph(ahora, e["celda"]),
                          Paragraph(estado, e["celda"])])
        tt = Table(datos, colWidths=[70 * mm, 18 * mm, 26 * mm, 30 * mm, 36 * mm], repeatRows=1)
        tt.setStyle(TableStyle([("BOX", (0, 0), (-1, -1), 0.5, BORDE), ("LINEBELOW", (0, 0), (-1, -2), 0.3, BORDE),
                                ("BACKGROUND", (0, 0), (-1, 0), colors.Color(0.95, 0.96, 0.97)),
                                ("TOPPADDING", (0, 0), (-1, -1), 2), ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
                                ("VALIGN", (0, 0), (-1, -1), "MIDDLE")]))
        historia += [Spacer(1, 3 * mm), Paragraph("Tratamientos que paga este recibo", e["celda"]), tt]
    historia += [Spacer(1, 12 * mm)]

    firmas = Table([["_" * 34, ""], [f"Recibido por: {pago.creado_por or ''}", ""]], colWidths=[90 * mm, 90 * mm])
    firmas.setStyle(TableStyle([("ALIGN", (0, 0), (-1, -1), "CENTER"), ("FONT", (0, 1), (-1, 1), "Helvetica", 8.5),
                                ("TEXTCOLOR", (0, 1), (-1, 1), GRIS)]))
    historia += [firmas, Spacer(1, 3 * mm),
                 Paragraph("Este recibo no es una factura fiscal.", e["sub"])]

    salida = BytesIO()
    doc = SimpleDocTemplate(
        salida, pagesize=MEDIA_CARTA, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=12 * mm,
        bottomMargin=10 * mm, title=f"Recibo {pago.numero} · {paciente.nombre_completo}",
        author=settings.CONSULTORIO_NOMBRE, pageCompression=1 if comprimir else 0,
    )

    def marca(canvas, documento):
        if not pago.anulado:
            return
        canvas.saveState()
        canvas.setFont("Helvetica-Bold", 60)
        canvas.setFillColor(colors.Color(0.8, 0.1, 0.1, alpha=0.18))
        canvas.translate(MEDIA_CARTA[0] / 2, MEDIA_CARTA[1] / 2)
        canvas.rotate(20)
        canvas.drawCentredString(0, 0, "ANULADO")
        canvas.restoreState()

    doc.build(historia, onFirstPage=marca)
    return salida.getvalue()
