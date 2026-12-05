"""Dibujo del odontograma FDI en SVG.

Cada diente es un cuadro con cinco caras (la clásica cruz): centro = oclusal
o incisal; arriba y abajo, vestibular y lingual/palatino; a los lados, mesial
y distal. Se dibuja visto de frente, como mirando al paciente:

- Arcada superior arriba (V arriba, palatino abajo); inferior abajo (L arriba,
  V abajo).
- Cuadrantes 1, 4, 5 y 8 (lado derecho del paciente) a la izquierda de la
  pantalla: su mesial queda a la derecha, hacia la línea media.

Colores según el tipo de registro: rojo = diagnóstico (por tratar), azul =
realizado aquí, verde = tratamiento previo de otro lugar.
"""

from collections import defaultdict

from django.utils.html import escape
from django.utils.safestring import mark_safe

from . import fdi

COLORES = {"diagnostico": "#d92d20", "realizado": "#1f5fbf", "existente": "#1a7f37"}
ROJO, AZUL = COLORES["diagnostico"], COLORES["realizado"]

# Color especial: relleno azul con borde rojo (restauración en mal estado).
MAL_ESTADO = "azul-rojo"


def trazo(color):
    """Color para líneas y letras (X, círculo, abreviatura)."""
    return ROJO if color == MAL_ESTADO else color


def estilo_muestra(color):
    """CSS de la muestra de color en tablas y listas."""
    if color == MAL_ESTADO:
        return f"background:{AZUL};box-shadow:inset 0 0 0 2px {ROJO}"
    return f"background:{color}"

LADO = 40            # tamaño del cuadro del diente
PASO = 46            # distancia entre dientes
CENTRO = (14, 26)    # el cuadro central va de 14 a 26
SEPARACION = 16      # hueco en la línea media
ALTO_FILA = 84

FILAS = {
    # (dientes de izquierda a derecha en pantalla, es_superior)
    "sup_perm": ([18, 17, 16, 15, 14, 13, 12, 11, 21, 22, 23, 24, 25, 26, 27, 28], True),
    "sup_temp": ([55, 54, 53, 52, 51, 61, 62, 63, 64, 65], True),
    "inf_temp": ([85, 84, 83, 82, 81, 71, 72, 73, 74, 75], False),
    "inf_perm": ([48, 47, 46, 45, 44, 43, 42, 41, 31, 32, 33, 34, 35, 36, 37, 38], False),
}
FILAS_POR_DENTICION = {
    "permanente": ["sup_perm", "inf_perm"],
    "temporal": ["sup_temp", "inf_temp"],
    "mixta": ["sup_perm", "sup_temp", "inf_temp", "inf_perm"],
}

_a, _b = CENTRO
POLIGONOS = {
    "arriba": f"0,0 {LADO},0 {_b},{_a} {_a},{_a}",
    "abajo": f"0,{LADO} {LADO},{LADO} {_b},{_b} {_a},{_b}",
    "izquierda": f"0,0 {_a},{_a} {_a},{_b} 0,{LADO}",
    "derecha": f"{LADO},0 {_b},{_a} {_b},{_b} {LADO},{LADO}",
    "centro": f"{_a},{_a} {_b},{_a} {_b},{_b} {_a},{_b}",
}


def posicion_de_caras(diente):
    """Qué cara FDI cae en cada posición del dibujo para este diente."""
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


def _hallazgo(nombre, mapa):
    """(símbolo, abreviatura, color propio) del hallazgo, o uno genérico si se escribió a mano."""
    h = mapa.get(nombre)
    if h:
        return h.simbolo, h.abrev, h.color
    return "texto", nombre[:3], ""


def color_de(registro, mapa):
    """Color con que se dibuja un registro: el del hallazgo si tiene uno, si no el de su tipo."""
    return _hallazgo(registro.hallazgo, mapa)[2] or COLORES.get(registro.tipo, "#6b7280")


def resumen_por_diente(registros, mapa=None):
    """{diente: {"caras": {cara: color}, "x": color, "circulo": color, "textos": [(abrev, color)]}}.

    `registros` deben venir ordenados del más antiguo al más reciente: lo
    último registrado manda en cada cara.
    """
    if mapa is None:
        from .models import HallazgoOdontograma

        mapa = HallazgoOdontograma.mapa()
    salida = defaultdict(lambda: {"caras": {}, "x": None, "circulo": None, "textos": []})
    for r in registros:
        simbolo, abrev, propio = _hallazgo(r.hallazgo, mapa)
        color = propio or COLORES.get(r.tipo, "#6b7280")
        d = salida[r.diente]
        if simbolo == "x":
            d["x"] = color
        elif simbolo == "circulo":
            d["circulo"] = color
        if simbolo == "caras" or (simbolo != "x" and r.caras):
            for cara in (r.caras or "MODVL"):
                d["caras"][cara] = color
        if abrev and (abrev, color) not in d["textos"]:
            d["textos"].append((abrev, color))
    return salida


def _diente_svg(diente, x, y, superior, estado, interactivo):
    caras = posicion_de_caras(diente)
    partes = [f'<g class="diente" data-diente="{diente}" transform="translate({x},{y})">']
    num_y = -6 if superior else LADO + 14
    txt_y = LADO + 13 if superior else -5
    partes.append(f'<text class="num" x="{LADO / 2}" y="{num_y}" text-anchor="middle">{diente}</text>')
    # Las caras en mal estado se dibujan al final para que su borde rojo quede encima.
    orden = sorted(POLIGONOS.items(), key=lambda par: bool(estado) and estado["caras"].get(caras[par[0]]) == MAL_ESTADO)
    for pos, puntos in orden:
        cara = caras[pos]
        relleno = estado["caras"].get(cara, "#ffffff") if estado else "#ffffff"
        extra = ""
        if relleno == MAL_ESTADO:
            relleno, extra = AZUL, f' style="stroke:{ROJO};stroke-width:2.5;stroke-linejoin:round"'
        titulo = f"{diente} · {fdi.CARAS[cara]}"
        partes.append(
            f'<polygon class="cara" data-cara="{cara}" points="{puntos}" fill="{relleno}"{extra}>'
            f"<title>{escape(titulo)}</title></polygon>"
        )
    if estado:
        if estado["circulo"]:
            partes.append(f'<circle cx="{LADO / 2}" cy="{LADO / 2}" r="{LADO / 2 + 3}" fill="none" '
                          f'stroke="{trazo(estado["circulo"])}" stroke-width="2.5" pointer-events="none"/>')
        if estado["x"]:
            partes.append(f'<path d="M-2,-2 L{LADO + 2},{LADO + 2} M{LADO + 2},-2 L-2,{LADO + 2}" '
                          f'stroke="{trazo(estado["x"])}" stroke-width="3" pointer-events="none"/>')
        if estado["textos"]:
            abrevs = estado["textos"][:3]
            ancho = LADO / len(abrevs)
            for i, (abrev, color) in enumerate(abrevs):
                partes.append(
                    f'<text class="abrev" x="{ancho * i + ancho / 2}" y="{txt_y}" text-anchor="middle" '
                    f'fill="{trazo(color)}">{escape(abrev)}</text>'
                )
    partes.append("</g>")
    return "".join(partes)


def svg(denticion, registros, interactivo=True):
    """SVG completo del odontograma para la dentición dada."""
    resumen = resumen_por_diente(registros)
    filas = FILAS_POR_DENTICION.get(denticion, FILAS_POR_DENTICION["permanente"])
    ancho_total = 16 * PASO + SEPARACION + 10
    partes = []
    y = 22
    for k, clave in enumerate(filas):
        dientes, superior = FILAS[clave]
        if k and not superior and FILAS[filas[k - 1]][1]:
            y += 14  # separa la arcada superior de la inferior
        n = len(dientes)
        inicio = (ancho_total - (n * PASO + SEPARACION)) / 2 + 3
        if denticion == "mixta" and clave in ("sup_temp", "inf_temp"):
            ly = y + LADO / 2 + 4
            partes.append(f'<text class="etiqueta-fila" x="{inicio - 14}" y="{ly}" text-anchor="end">Primarios</text>')
        for i, d in enumerate(dientes):
            x = inicio + i * PASO + (SEPARACION if i >= n // 2 else 0)
            partes.append(_diente_svg(d, x, y, superior, resumen.get(d), interactivo))
        y += ALTO_FILA
    alto = y - ALTO_FILA + LADO + 26
    medio = ancho_total / 2
    linea = f'<line x1="{medio}" y1="0" x2="{medio}" y2="{alto}" class="linea-media"/>'
    clase = "odontograma interactivo" if interactivo else "odontograma"
    return mark_safe(
        f'<svg class="{clase}" viewBox="0 0 {ancho_total} {alto}" role="img" '
        f'aria-label="Odontograma {escape(denticion)}">{linea}{"".join(partes)}</svg>'
    )


def dientes_de(denticion):
    return fdi.dientes_de(denticion)
