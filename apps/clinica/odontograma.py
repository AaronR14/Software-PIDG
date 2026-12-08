"""Dibujo del odontograma FDI en SVG, con dientes realistas (ver `dientes.py`).

Cada arcada se ve en dos filas, como mirando al paciente de frente:

- Vista **vestibular**: corona y raíces, con la línea de la encía. Muestra
  las caras V, M, D y O, coronas, endodoncias, implantes y ausentes.
- Vista **oclusal**: la cara de masticación con las cinco caras (la cruz
  clásica recortada al contorno del diente). Arcada superior con vestibular
  arriba; inferior con vestibular abajo.
- Cuadrantes 1, 4, 5 y 8 (lado derecho del paciente) a la izquierda de la
  pantalla: su mesial queda a la derecha, hacia la línea media.

Colores según el tipo de registro: rojo = diagnóstico (por tratar), azul =
realizado aquí, verde = tratamiento previo de otro lugar. Un hallazgo con
color propio se dibuja siempre con ese color.
"""

from collections import defaultdict

from django.utils.html import escape
from django.utils.safestring import mark_safe

from . import dientes as anat
from . import fdi

COLORES = {"diagnostico": "#d92d20", "realizado": "#1f5fbf", "existente": "#1a7f37"}
ROJO, AZUL = COLORES["diagnostico"], COLORES["realizado"]

# Color especial: relleno azul con borde rojo (restauración en mal estado).
MAL_ESTADO = "azul-rojo"


def trazo(color):
    """Color para líneas y letras (X, contorno, abreviatura)."""
    return ROJO if color == MAL_ESTADO else color


def relleno(color):
    return AZUL if color == MAL_ESTADO else color


def estilo_muestra(color):
    """CSS de la muestra de color en tablas y listas."""
    if color == MAL_ESTADO:
        return f"background:{AZUL};box-shadow:inset 0 0 0 2px {ROJO}"
    return f"background:{color}"


FILAS = {
    # (dientes de izquierda a derecha en pantalla, es_superior)
    "sup_perm": ([18, 17, 16, 15, 14, 13, 12, 11, 21, 22, 23, 24, 25, 26, 27, 28], True),
    "sup_temp": ([55, 54, 53, 52, 51, 61, 62, 63, 64, 65], True),
    "inf_temp": ([85, 84, 83, 82, 81, 71, 72, 73, 74, 75], False),
    "inf_perm": ([48, 47, 46, 45, 44, 43, 42, 41, 31, 32, 33, 34, 35, 36, 37, 38], False),
}
# (fila, con vista vestibular)
FILAS_POR_DENTICION = {
    "permanente": [("sup_perm", True), ("inf_perm", True)],
    "temporal": [("sup_temp", True), ("inf_temp", True)],
    "mixta": [("sup_perm", True), ("sup_temp", True), ("inf_temp", True), ("inf_perm", True)],
}

ESPACIO = 4          # entre dientes vecinos
LINEA_MEDIA = 8      # hueco extra en la línea media
CARRIL = 26          # espacio para las abreviaturas, al final de las raíces
MARGEN = 14


def posicion_de_caras(diente):
    """Qué cara FDI cae en cada posición del dibujo oclusal para este diente."""
    cuadrante = diente // 10
    superior = cuadrante in (1, 2, 5, 6)
    derecho_paciente = cuadrante in (1, 4, 5, 8)
    return {
        "arriba": "V" if superior else "L",
        "abajo": "L" if superior else "V",
        "izquierda": "D" if derecho_paciente else "M",
        "derecha": "M" if derecho_paciente else "D",
        "centro": "O",
    }


def nombre_diente(diente):
    """«Primer molar superior derecho», «Incisivo central inferior izquierdo (temporal)»…"""
    cuadrante, pieza = divmod(diente, 10)
    temporal = cuadrante >= 5
    if temporal:
        nombres = {1: "Incisivo central", 2: "Incisivo lateral", 3: "Canino", 4: "Primer molar", 5: "Segundo molar"}
    else:
        nombres = {1: "Incisivo central", 2: "Incisivo lateral", 3: "Canino", 4: "Primer premolar",
                   5: "Segundo premolar", 6: "Primer molar", 7: "Segundo molar", 8: "Tercer molar"}
    arcada = "superior" if anat.es_superior(diente) else "inferior"
    lado = "derecho" if anat.es_derecho(diente) else "izquierdo"
    return f"{nombres[pieza]} {arcada} {lado}" + (" (temporal)" if temporal else "")


def _hallazgo(nombre, mapa):
    """(símbolo, abreviatura, color propio) del hallazgo, o uno genérico si se escribió a mano."""
    h = mapa.get(nombre)
    if h:
        return h.simbolo, h.abrev, h.color
    return "texto", nombre[:3], ""


def color_de(registro, mapa):
    """Color con que se dibuja un registro: el del hallazgo si tiene uno, si no el de su tipo."""
    return _hallazgo(registro.hallazgo, mapa)[2] or COLORES.get(registro.tipo, "#6b7280")


def _estado_vacio():
    return {"caras": {}, "x": None, "circulo": None, "textos": [],
            "conducto": None, "implante": None, "ausente": None}


def resumen_por_diente(registros, mapa=None):
    """{diente: {"caras": {cara: color}, "x", "circulo", "conducto", "implante", "ausente": color, "textos": [(abrev, color)]}}.

    `registros` deben venir ordenados del más antiguo al más reciente: lo
    último registrado manda en cada cara.
    """
    if mapa is None:
        from .models import HallazgoOdontograma

        mapa = HallazgoOdontograma.mapa()
    salida = defaultdict(_estado_vacio)
    for r in registros:
        simbolo, abrev, propio = _hallazgo(r.hallazgo, mapa)
        color = propio or COLORES.get(r.tipo, "#6b7280")
        d = salida[r.diente]
        if simbolo in ("x", "ausente"):
            d["x"] = color
        if simbolo in ("circulo", "conducto", "implante", "ausente"):
            d[simbolo] = color
        if simbolo == "implante":
            d["ausente"] = None
        if simbolo == "caras" or (simbolo not in ("x", "ausente") and r.caras):
            for cara in (r.caras or "MODVL"):
                d["caras"][cara] = color
        if abrev and (abrev, color) not in d["textos"]:
            d["textos"].append((abrev, color))
    return salida


# ------------------------------------------------------------------- dibujo


def _defs(p):
    """Degradados del esmalte, la raíz y el implante (ids con prefijo `p`)."""
    return (
        "<defs>"
        f'<linearGradient id="{p}-esmalte" x1="0" x2="1" y1="0" y2="0">'
        '<stop offset="0" stop-color="#e9e4d6"/><stop offset=".38" stop-color="#ffffff"/>'
        '<stop offset=".7" stop-color="#f8f6ef"/><stop offset="1" stop-color="#ddd6c4"/></linearGradient>'
        f'<linearGradient id="{p}-leche" x1="0" x2="1" y1="0" y2="0">'
        '<stop offset="0" stop-color="#e4eaee"/><stop offset=".38" stop-color="#ffffff"/>'
        '<stop offset=".7" stop-color="#f7f9fa"/><stop offset="1" stop-color="#d6dee4"/></linearGradient>'
        f'<radialGradient id="{p}-oclusal-leche" cx=".5" cy=".45" r=".6">'
        '<stop offset="0" stop-color="#ffffff"/><stop offset=".65" stop-color="#f4f7f8"/>'
        '<stop offset="1" stop-color="#d3dce2"/></radialGradient>'
        f'<linearGradient id="{p}-raiz" x1="0" x2="1" y1="0" y2="0">'
        '<stop offset="0" stop-color="#d9c294"/><stop offset=".42" stop-color="#f3e6c8"/>'
        '<stop offset="1" stop-color="#cfb581"/></linearGradient>'
        f'<radialGradient id="{p}-oclusal" cx=".5" cy=".45" r=".6">'
        '<stop offset="0" stop-color="#ffffff"/><stop offset=".65" stop-color="#f6f3ea"/>'
        '<stop offset="1" stop-color="#ddd5c2"/></radialGradient>'
        f'<linearGradient id="{p}-titanio" x1="0" x2="1" y1="0" y2="0">'
        '<stop offset="0" stop-color="#8a96a3"/><stop offset=".45" stop-color="#e3e8ee"/>'
        '<stop offset="1" stop-color="#7c8794"/></linearGradient>'
        "</defs>"
    )


def _zona(path_o_puntos, color, cara, poligono=False):
    etiqueta = "polygon points" if poligono else "path d"
    cierre = "polygon" if poligono else "path"
    if color == MAL_ESTADO:
        estilo = f'fill="{AZUL}" fill-opacity=".8" style="stroke:{ROJO};stroke-width:2.5;stroke-linejoin:round"'
    elif color:
        estilo = f'fill="{color}" fill-opacity=".78"'
    else:
        estilo = 'fill="#fff" fill-opacity="0"'
    return f'<{etiqueta}="{path_o_puntos}" class="cara" data-cara="{cara}" {estilo}></{cierre}>'


def vista_vestibular(diente, estado, p):
    """Corona y raíces del diente en coordenadas locales (sin voltear)."""
    f = anat.forma(diente)
    estado = estado or _estado_vacio()
    clip = f"{p}-cv{diente}"
    corona = anat.corona(f)
    partes = []
    if estado["implante"]:
        cuerpo, roscas = anat.implante(f)
        partes.append(f'<path class="implante" d="{cuerpo}" fill="url(#{p}-titanio)"/>'
                      f'<path d="{roscas}" class="roscas" clip-path="url(#{clip}-i)"/>'
                      f'<clipPath id="{clip}-i"><path d="{cuerpo}"/></clipPath>')
    else:
        for clase, d in anat.raices(f):
            partes.append(f'<path class="{clase}" d="{d}" fill="url(#{p}-raiz)"/>')
    partes.append(f'<clipPath id="{clip}"><path d="{corona}"/></clipPath>')
    esmalte = "leche" if f.temporal else "esmalte"
    partes.append(f'<path class="corona" d="{corona}" fill="url(#{p}-{esmalte})"/>')
    zonas = anat.zonas_vestibulares(f)
    partes.append(f'<g clip-path="url(#{clip})">')
    # Todas las zonas se dibujan (transparentes si no tienen nada) para poder tocarlas.
    for cara in ("M", "D", "O", "V", "C"):
        partes.append(_zona(zonas[cara], estado["caras"].get(cara), cara))
    partes.append("</g>")
    if estado["circulo"]:
        c = estado["circulo"]
        partes.append(f'<path d="{corona}" fill="{relleno(c)}" fill-opacity=".2" stroke="{trazo(c)}" '
                      f'stroke-width="2.6" class="marca"/>')
    if estado["conducto"]:
        partes.append(f'<path d="{anat.conductos(f)}" fill="none" stroke="{trazo(estado["conducto"])}" '
                      f'stroke-width="3" stroke-linecap="round" class="marca"/>')
    if estado["x"]:
        a, h, L = f.ancho / 2, f.alto_corona, f.largo_raiz
        partes.append(f'<path d="M{-a},{-L * .9:.0f} L{a},{h} M{a},{-L * .9:.0f} L{-a},{h}" stroke="{trazo(estado["x"])}" '
                      f'stroke-width="3" stroke-linecap="round" class="marca"/>')
    return "".join(partes)


def vista_oclusal(diente, estado, p):
    f = anat.forma(diente)
    estado = estado or _estado_vacio()
    clip = f"{p}-co{diente}"
    contorno = anat.oclusal(f)
    partes = [f'<clipPath id="{clip}"><path d="{contorno}"/></clipPath>',
              f'<path class="oclusal" d="{contorno}" fill="url(#{p}-oclusal{"-leche" if f.temporal else ""})"/>',
              f'<path class="surcos" d="{anat.surcos(f)}" clip-path="url(#{clip})"/>',
              f'<g clip-path="url(#{clip})">']
    for cara, puntos in anat.zonas_oclusales(f).items():
        if cara == "C":
            if estado["caras"].get("C"):
                partes.append(_zona(puntos, estado["caras"]["C"], "C", poligono=True).replace('class="cara"', 'class="cara solo-dibujo"'))
            continue
        partes.append(_zona(puntos, estado["caras"].get(cara), cara, poligono=True))
    partes.append("</g>")
    if estado["circulo"]:
        c = estado["circulo"]
        partes.append(f'<path d="{contorno}" fill="none" stroke="{trazo(c)}" stroke-width="2.6" class="marca"/>')
    if estado["x"]:
        a, v, l = f.ancho / 2, f.hondo_v, f.hondo_l
        partes.append(f'<path d="M{-a},{-v} L{a},{l} M{a},{-v} L{-a},{l}" stroke="{trazo(estado["x"])}" '
                      f'stroke-width="3" stroke-linecap="round" class="marca"/>')
    return "".join(partes)


def _titulo(diente, estado):
    texto = f"{diente} · {nombre_diente(diente)}"
    return f"<title>{escape(texto)}</title>"


class _Fila:
    """Una arcada: dientes, posición x de cada uno y medidas máximas."""

    def __init__(self, clave, con_vestibular, ancho_total):
        self.dientes, self.superior = FILAS[clave]
        self.con_vestibular = con_vestibular
        self.formas = {d: anat.forma(d) for d in self.dientes}
        mitad = len(self.dientes) // 2
        anchos = [self.formas[d].ancho + ESPACIO for d in self.dientes]
        total = sum(anchos) + LINEA_MEDIA
        x = (ancho_total - total) / 2
        self.x = {}
        for i, d in enumerate(self.dientes):
            if i == mitad:
                x += LINEA_MEDIA
            self.x[d] = x + anchos[i] / 2
            x += anchos[i]
        self.raiz = max(f.largo_raiz for f in self.formas.values())
        self.corona = max(f.alto_corona for f in self.formas.values()) * 1.07
        self.hondo_v = max(f.hondo_v for f in self.formas.values())
        self.hondo_l = max(f.hondo_l for f in self.formas.values())

    @staticmethod
    def ancho(clave):
        dientes = FILAS[clave][0]
        return sum(anat.forma(d).ancho + ESPACIO for d in dientes) + LINEA_MEDIA


def _encia(fila, y_cuello):
    """Línea de la encía: festonea sobre cada cuello (más alta en el centro del diente) y baja entre dientes."""
    s = 1 if fila.superior else -1
    papila = y_cuello + s * 4
    puntos = []
    for d in fila.dientes:
        f, cx = fila.formas[d], fila.x[d]
        a, n = f.ancho / 2 + ESPACIO / 2, anat.cuello(f)
        ini, fin = cx - a, cx + a
        cima = y_cuello - s * (anat.festoneo(f) + 1.5)
        puntos.append(f"{'L' if puntos else 'M'}{ini:.1f},{papila:.1f}")
        puntos.append(f"C{(ini + cx - n) / 2:.1f},{papila:.1f} {cx - n * .55:.1f},{cima:.1f} {cx:.1f},{cima:.1f}")
        puntos.append(f"C{cx + n * .55:.1f},{cima:.1f} {(fin + cx + n) / 2:.1f},{papila:.1f} {fin:.1f},{papila:.1f}")
    return f'<path class="encia" d="{" ".join(puntos)}"/>'


def _diente(d, fila, estado, p, y_vest, y_ocl, y_num, alto_fondo, y_fondo, y_carril, interactivo):
    f = fila.formas[d]
    cx = fila.x[d]
    sx = 1 if anat.es_derecho(d) else -1
    sy = 1 if fila.superior else -1
    clases = "diente"
    estado = estado or None
    if estado and estado["ausente"]:
        clases += " ausente"
    partes = [f'<g class="{clases}" data-diente="{d}">{_titulo(d, estado)}',
              f'<rect class="fondo" x="{cx - f.ancho / 2 - ESPACIO / 2:.1f}" y="{y_fondo:.1f}" '
              f'width="{f.ancho + ESPACIO:.1f}" height="{alto_fondo:.1f}" rx="8"/>']
    if y_vest is not None:
        partes.append(f'<g class="vestibular" transform="translate({cx:.1f},{y_vest:.1f}) scale({sx},{sy})">'
                      f"{vista_vestibular(d, estado, p)}</g>")
    partes.append(f'<g class="vista-oclusal" transform="translate({cx:.1f},{y_ocl:.1f}) scale({sx},{sy})">'
                  f"{vista_oclusal(d, estado, p)}</g>")
    partes.append(f'<text class="num" x="{cx:.1f}" y="{y_num:.1f}" text-anchor="middle">{d}</text>')
    if estado and estado["textos"]:
        for i, (abrev, color) in enumerate(estado["textos"][:3]):
            y = y_carril + i * 12
            partes.append(f'<text class="abrev" x="{cx:.1f}" y="{y:.1f}" text-anchor="middle" '
                          f'fill="{trazo(color)}">{escape(abrev)}</text>')
    partes.append("</g>")
    return "".join(partes)


def svg(denticion, registros, interactivo=True, prefijo="o"):
    """SVG completo del odontograma para la dentición dada."""
    resumen = resumen_por_diente(registros)
    filas_def = FILAS_POR_DENTICION.get(denticion, FILAS_POR_DENTICION["permanente"])
    ancho_total = max(_Fila.ancho(c) for c, _ in filas_def) + 2 * MARGEN + 70
    filas = [_Fila(c, v, ancho_total) for c, v in filas_def]
    partes, y = [], MARGEN
    for k, fila in enumerate(filas):
        y_vest = None
        inicio = y
        if fila.superior:
            if fila.con_vestibular:
                y_carril = y + 10
                y_vest = y + CARRIL + fila.raiz
                y_ocl = y_vest + fila.corona + 10 + fila.hondo_v
            else:
                y_carril = None
                y_ocl = y + 6 + fila.hondo_v
            y_num = y_ocl + fila.hondo_l + 16
            fin = y_num + 6
            if y_carril is None:
                y_carril = y_num + 13
                fin += 12
        else:
            if k and filas[k - 1].superior:
                y += 18  # separa la arcada superior de la inferior
                inicio = y
            y_num = y + 12
            y_ocl = y_num + 8 + fila.hondo_l
            if fila.con_vestibular:
                y_vest = y_ocl + fila.hondo_v + 10 + fila.corona
                y_carril = y_vest + fila.raiz + 12
                fin = y_carril + 26
            else:
                y_carril = y_ocl + fila.hondo_v + 14
                fin = y_carril + 16
        if fila.con_vestibular:
            partes.append(_encia(fila, y_vest))
        if denticion == "mixta" and fila.dientes[0] >= 50:
            partes.append(f'<text class="etiqueta-fila" x="{fila.x[fila.dientes[0]] - 30:.1f}" '
                          f'y="{(y_ocl + y_vest) / 2 if y_vest else y_ocl:.1f}" text-anchor="end">Temporales</text>')
        for d in fila.dientes:
            partes.append(_diente(d, fila, resumen.get(d), prefijo, y_vest, y_ocl, y_num,
                                  fin - inicio, inicio, y_carril, interactivo))
        y = fin
    alto = y + MARGEN
    medio = ancho_total / 2
    linea = f'<line x1="{medio}" y1="{MARGEN}" x2="{medio}" y2="{alto - MARGEN}" class="linea-media"/>'
    clase = "odontograma realista interactivo" if interactivo else "odontograma realista"
    return mark_safe(
        f'<svg class="{clase}" viewBox="0 0 {ancho_total:.0f} {alto:.0f}" role="img" '
        f'aria-label="Odontograma {escape(denticion)}">{_defs(prefijo)}{linea}{"".join(partes)}</svg>'
    )


def diente_grande(diente, estado, prefijo="g"):
    """Un diente solo, en grande: vista vestibular y oclusal lado a lado (panel del diente)."""
    f = anat.forma(diente)
    sx = 1 if anat.es_derecho(diente) else -1
    sy = 1 if anat.es_superior(diente) else -1
    ancho_v = f.ancho + 28
    ancho_o = f.ancho + 36
    alto = f.largo_raiz * 1.06 + f.alto_corona * 1.1 + 16
    centro_o = ancho_v + ancho_o / 2
    y_v = 8 + f.largo_raiz * 1.06 if sy == 1 else 8 + f.alto_corona * 1.1
    y_o = alto / 2
    caras = posicion_de_caras(diente)
    medio_o = (f.hondo_v + f.hondo_l) / 2 + 12
    letras = {"arriba": (centro_o, y_o - medio_o - 2), "abajo": (centro_o, y_o + medio_o + 8),
              "izquierda": (centro_o - f.ancho / 2 - 9, y_o + 3), "derecha": (centro_o + f.ancho / 2 + 9, y_o + 3)}
    y_cervical = y_v + sy * f.alto_corona * .12
    rotulos = f'<text class="rotulo-cara" x="2" y="{y_cervical + 3:.1f}" text-anchor="start">C</text>' + "".join(f'<text class="rotulo-cara" x="{x:.1f}" y="{y:.1f}" text-anchor="middle">{caras[pos]}</text>'
                      for pos, (x, y) in letras.items())
    clases = "diente" + (" ausente" if estado and estado["ausente"] else "")
    return mark_safe(
        f'<svg class="diente-grande" viewBox="0 0 {ancho_v + ancho_o:.0f} {alto:.0f}" role="img" '
        f'aria-label="Diente {diente}">{_defs(prefijo)}<g class="{clases}" data-diente="{diente}">'
        f'<g class="vestibular" transform="translate({ancho_v / 2:.1f},{y_v:.1f}) scale({sx},{sy})">'
        f"{vista_vestibular(diente, estado, prefijo)}</g>"
        f'<g class="vista-oclusal" transform="translate({centro_o:.1f},{y_o:.1f}) scale({sx * 1.25},{sy * 1.25})">'
        f"{vista_oclusal(diente, estado, prefijo)}</g></g>{rotulos}</svg>"
    )


def dientes_de(denticion):
    return fdi.dientes_de(denticion)
