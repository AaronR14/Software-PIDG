"""Dibujo propio de cada diente para el odontograma (SVG, sin imágenes de terceros).

Cada diente se dibuja en dos vistas:

- **Vestibular**: corona y raíces vistas de frente. Coordenadas locales con
  el cuello (límite amelocementario en las caras proximales) en y = 0, la
  corona hacia +y y las raíces hacia −y (como un diente superior). Mesial
  queda hacia +x. Los inferiores se dan vuelta en y; los del lado izquierdo
  del paciente (cuadrantes 2, 3, 6 y 7), en x.
- **Oclusal**: la cara de masticación vista desde abajo (superiores) o desde
  arriba (inferiores). Vestibular hacia −y, palatino o lingual hacia +y,
  mesial hacia +x; se da vuelta igual que la vestibular.

Las medidas están en unidades del dibujo (aprox. px a escala 1) y siguen las
proporciones habituales de la anatomía dental, simplificadas.
"""

from dataclasses import dataclass, replace


@dataclass(frozen=True)
class Forma:
    ancho: float        # mesiodistal de la corona
    alto_corona: float
    largo_raiz: float
    borde: str          # incisal | canino | premolar | molar2 | molar3
    raices: int         # 1, 2 (bífida o mesial/distal) o 3 (dos vestibulares + palatina)
    hondo_v: float      # profundidad vestibular en la vista oclusal (desde el centro)
    hondo_l: float      # profundidad palatina / lingual
    estrecho_l: float   # cuánto se estrecha hacia lingual (1 = nada)
    furca: float = .32  # altura de la furca como fracción del largo de la raíz
    temporal: bool = False


SUPERIORES = {
    1: Forma(44, 50, 60, "incisal", 1, 12, 14, .38),
    2: Forma(35, 44, 56, "incisal", 1, 10, 13, .40),
    3: Forma(40, 50, 78, "canino", 1, 16, 16, .45),
    4: Forma(36, 42, 64, "premolar", 2, 19, 18, .78, furca=.55),
    5: Forma(35, 40, 64, "premolar", 1, 19, 18, .80),
    6: Forma(50, 40, 60, "molar2", 3, 24, 24, .86),
    7: Forma(46, 38, 56, "molar2", 3, 23, 22, .84),
    8: Forma(42, 36, 48, "molar2", 3, 21, 20, .82, furca=.5),
}
INFERIORES = {
    1: Forma(28, 40, 58, "incisal", 1, 9, 11, .55),
    2: Forma(30, 40, 60, "incisal", 1, 10, 12, .55),
    3: Forma(36, 48, 72, "canino", 1, 15, 15, .50),
    4: Forma(35, 42, 64, "premolar", 1, 17, 14, .60),
    5: Forma(36, 40, 64, "premolar", 1, 18, 17, .82),
    6: Forma(54, 38, 58, "molar3", 2, 22, 21, .90),
    7: Forma(50, 36, 56, "molar2", 2, 21, 20, .90),
    8: Forma(46, 34, 48, "molar2", 2, 20, 19, .88, furca=.45),
}
PRIMARIOS = {
    1: Forma(32, 32, 40, "incisal", 1, 10, 11, .45),
    2: Forma(27, 29, 38, "incisal", 1, 9, 10, .48),
    3: Forma(30, 34, 46, "canino", 1, 13, 13, .50),
    4: Forma(36, 28, 36, "molar2", 3, 17, 16, .80, furca=.2),
    5: Forma(44, 30, 38, "molar2", 3, 21, 20, .86, furca=.2),
}
PRIMARIOS_INFERIORES = {
    1: Forma(24, 30, 38, "incisal", 1, 8, 9, .55),
    2: Forma(26, 30, 38, "incisal", 1, 8, 10, .55),
    3: Forma(29, 33, 44, "canino", 1, 12, 12, .50),
    4: Forma(38, 27, 36, "molar2", 2, 16, 15, .82, furca=.2),
    5: Forma(46, 29, 38, "molar3", 2, 20, 19, .88, furca=.2),
}


# Los temporales: corona más blanca y abombada, cuello marcado, raíces cortas y abiertas (molares).
PRIMARIOS = {k: replace(v, temporal=True) for k, v in PRIMARIOS.items()}
PRIMARIOS_INFERIORES = {k: replace(v, temporal=True) for k, v in PRIMARIOS_INFERIORES.items()}


def forma(diente):
    cuadrante, pieza = divmod(diente, 10)
    if cuadrante >= 5:
        tabla = PRIMARIOS if cuadrante in (5, 6) else PRIMARIOS_INFERIORES
    else:
        tabla = SUPERIORES if cuadrante in (1, 2) else INFERIORES
    return tabla[pieza]


def es_superior(diente):
    return diente // 10 in (1, 2, 5, 6)


def es_derecho(diente):
    """Lado derecho del paciente (a la izquierda de la pantalla)."""
    return diente // 10 in (1, 4, 5, 8)


def _n(v):
    return f"{v:.1f}".rstrip("0").rstrip(".")


def _p(*pares):
    return " ".join(f"{_n(x)},{_n(y)}" for x, y in pares)


def cuello(f):
    """Semiancho del cuello del diente."""
    factor = {"incisal": .6, "canino": .62, "premolar": .64}.get(f.borde, .74)
    return f.ancho / 2 * (factor - .08 if f.temporal else factor)


def festoneo(f):
    """Cuánto sube el límite amelocementario en el centro de la cara vestibular."""
    return 3 if f.borde.startswith("molar") else 6


# ------------------------------------------------------------------ vestibular


def corona(f):
    """Contorno de la corona en vista vestibular."""
    a, h, n, s = f.ancho / 2, f.alto_corona, cuello(f), festoneo(f)
    hc = h * {"incisal": .62, "canino": .46, "premolar": .4}.get(f.borde, .36)
    d = [f"M{_p((-n, 0))}",
         f"C{_p((-n - (a - n) * .45, h * .04), (-a, hc * .45), (-a, hc))}"]
    if f.borde == "incisal":
        d += [f"C{_p((-a, h * .88), (-a * .95, h * .99), (-a * .76, h))}",
              f"Q{_p((0, h * 1.03), (a * .84, h * .995))}",
              f"C{_p((a * .98, h * .97), (a, h * .88))} {_p((a, hc))}"]
    elif f.borde in ("canino", "premolar"):
        punta = 1.07 if f.borde == "canino" else 1.02
        hombro = .8 if f.borde == "canino" else .86
        d += [f"C{_p((-a, h * .62), (-a * .9, h * hombro - 2), (-a * .7, h * hombro))}",
              f"C{_p((-a * .4, h * (hombro + .05)), (-a * .16, h * punta), (0, h * punta))}",
              f"C{_p((a * .16, h * punta), (a * .4, h * (hombro + .05)), (a * .7, h * hombro))}",
              f"C{_p((a * .9, h * hombro - 2), (a, h * .62), (a, hc))}"]
    else:
        cuspides = 3 if f.borde == "molar3" else 2
        d.append(f"C{_p((-a, h * .66), (-a * .97, h * .84), (-a * .86, h * .9))}")
        x0, paso = -a * .86, a * 1.72 / cuspides
        for i in range(cuspides):
            x1 = x0 + paso
            d.append(f"C{_p((x0 + paso * .2, h * 1.06), (x1 - paso * .2, h * 1.06), (x1, h * .92 if i < cuspides - 1 else h * .9))}")
            x0 = x1
        d.append(f"C{_p((a * .97, h * .84), (a, h * .66), (a, hc))}")
    d += [f"C{_p((a, hc * .45), (n + (a - n) * .45, h * .04), (n, 0))}",
          f"Q{_p((0, -2 * s), (-n, 0))}Z"]
    return " ".join(d)


def _raiz_simple(n, largo, ancho_punta=.42, inclinacion=-.12, base=4):
    ax = n * inclinacion
    return (f"M{_p((-n, base))} C{_p((-n * 1.02, -largo * .45), (-n * ancho_punta * 1.4, -largo * .92), (ax - n * .14, -largo))} "
            f"Q{_p((ax, -largo * 1.015), (ax + n * .14, -largo))} "
            f"C{_p((n * ancho_punta * 1.4, -largo * .92), (n * 1.02, -largo * .45), (n, base))}Z")


def _raiz_doble(n, largo, furca, abre=1.0, base=4):
    """Dos raíces (distal a la izquierda, mesial a la derecha) que se separan en la furca."""
    fy = -largo * furca
    ad, am = -n * .62 * abre, n * .55 * abre
    return (f"M{_p((-n, base))} C{_p((-n * 1.04, -largo * .5), (ad - n * .3, -largo * .9), (ad - n * .08, -largo))} "
            f"Q{_p((ad + n * .08, -largo * 1.02), (ad + n * .2, -largo * .97))} "
            f"C{_p((ad + n * .32, -largo * .7), (-n * .1, fy - 4), (0, fy))} "
            f"C{_p((n * .1, fy - 4), (am - n * .3, -largo * .72), (am - n * .2, -largo * .98))} "
            f"Q{_p((am - n * .06, -largo * 1.02), (am + n * .08, -largo * .99))} "
            f"C{_p((am + n * .3, -largo * .9), (n * 1.04, -largo * .5), (n, base))}Z")


def raices(f):
    """[(clase, path)] de las raíces, de atrás hacia adelante."""
    n, L = cuello(f), f.largo_raiz
    if f.raices == 1:
        return [("raiz", _raiz_simple(n, L, .34 if f.borde in ("canino", "incisal") else .42))]
    if f.raices == 2:
        abre = .7 if f.borde == "premolar" else 1.45 if f.temporal else 1.0
        return [("raiz", _raiz_doble(n, L, f.furca, abre))]
    palatina = _raiz_simple(n * .5, L * 1.04, .5, .1)
    return [("raiz atras", palatina), ("raiz", _raiz_doble(n, L * .92, f.furca, 1.5 if f.temporal else 1.05))]


def conductos(f):
    """Path del conducto (endodoncia) desde la cámara pulpar hasta cada ápice."""
    n, L, h = cuello(f), f.largo_raiz, f.alto_corona
    camara = h * .28
    if f.raices == 1:
        ax = n * -.12
        return f"M0,{_n(camara)} C{_p((0, -L * .3), (ax, -L * .7), (ax, -L * .95))}"
    abre = .7 if f.borde == "premolar" else 1.0
    ad, am = -n * .62 * abre + n * .07, n * .55 * abre + n * .01
    largo = L * (.92 if f.raices == 3 else 1)
    d = (f"M{_p((-n * .3, camara))} L{_p((n * .3, camara))} "
         f"M{_p((-n * .3, camara))} C{_p((-n * .35, -largo * .3), (ad, -largo * .6), (ad, -largo * .94))} "
         f"M{_p((n * .3, camara))} C{_p((n * .35, -largo * .3), (am, -largo * .6), (am, -largo * .94))}")
    if f.raices == 3:
        d += f" M0,{_n(camara)} L{_p((n * .05, -L * .98))}"
    return d


def implante(f):
    """Tornillo de implante en lugar de la raíz."""
    n, L = cuello(f) * .62, f.largo_raiz * .86
    cuerpo = (f"M{_p((-n, 2))} L{_p((-n, -L * .8))} Q{_p((-n, -L), (0, -L))} "
              f"Q{_p((n, -L), (n, -L * .8))} L{_p((n, 2))}Z")
    roscas = " ".join(f"M{_p((-n - 2, -y))} L{_p((n + 2, -y - 4))}" for y in range(6, int(L * .82), 7))
    return cuerpo, roscas


def zonas_vestibulares(f):
    """Zonas de la corona vestibular donde se pintan las caras (se recortan con la corona)."""
    a, h = f.ancho / 2, f.alto_corona
    m = a * .42
    return {
        "V": f"M{_p((-m, h * .3))} L{_p((m, h * .3))} L{_p((m, h * .76))} L{_p((-m, h * .76))}Z",
        # Cervical: el tercio del cuello por vestibular (caries clase V, abfracción).
        "C": f"M{_p((-m, -12))} L{_p((m, -12))} L{_p((m, h * .3))} L{_p((-m, h * .3))}Z",
        "M": f"M{_p((m, -12))} L{_p((a + 4, -12))} L{_p((a + 4, h * 1.1))} L{_p((m, h * 1.1))} L{_p((m, h * .76))} L{_p((m, -12))}Z",
        "D": f"M{_p((-m, -12))} L{_p((-a - 4, -12))} L{_p((-a - 4, h * 1.1))} L{_p((-m, h * 1.1))}Z",
        "O": f"M{_p((-m, h * .76))} L{_p((m, h * .76))} L{_p((m, h * 1.1))} L{_p((-m, h * 1.1))}Z",
    }


# --------------------------------------------------------------------- oclusal


def oclusal(f):
    """Contorno de la cara oclusal."""
    a, v, l, k = f.ancho / 2 * .96, f.hondo_v, f.hondo_l, f.estrecho_l
    if f.borde == "incisal":
        # Borde vestibular curvo y cíngulo hacia palatino.
        return (f"M{_p((-a, -v * .1))} C{_p((-a * .9, -v * .9), (-a * .4, -v), (0, -v))} "
                f"C{_p((a * .4, -v), (a * .9, -v * .9), (a, -v * .1))} "
                f"C{_p((a * .95, l * .45), (a * k, l), (0, l))} "
                f"C{_p((-a * k, l), (-a * .95, l * .45), (-a, -v * .1))}Z")
    return (f"M{_p((-a, 0))} C{_p((-a, -v * .72), (-a * .62, -v), (0, -v))} "
            f"C{_p((a * .62, -v), (a, -v * .72), (a, 0))} "
            f"C{_p((a, l * .72), (a * k * .7 + a * .1, l), (0, l))} "
            f"C{_p((-a * k * .7 - a * .1, l), (-a, l * .72), (-a, 0))}Z")


def surcos(f):
    """Surcos y fosas de la cara oclusal (líneas suaves)."""
    a, v, l = f.ancho / 2, f.hondo_v, f.hondo_l
    if f.borde == "incisal":
        return f"M{_p((-a * .72, -v * .35))} Q{_p((0, -v * .72), (a * .72, -v * .35))}"
    if f.borde == "canino":
        return (f"M{_p((-a * .62, -v * .05))} L{_p((0, -v * .38))} L{_p((a * .62, -v * .05))} "
                f"M{_p((0, -v * .38))} L{_p((0, l * .45))}")
    if f.borde == "premolar":
        return (f"M{_p((-a * .5, -v * .05))} C{_p((-a * .2, v * .12), (a * .2, v * .12), (a * .5, -v * .05))} "
                f"M{_p((-a * .5, -v * .05))} l-3,-4 M{_p((-a * .5, -v * .05))} l-3,4 "
                f"M{_p((a * .5, -v * .05))} l3,-4 M{_p((a * .5, -v * .05))} l3,4")
    # Molares: surco central en zigzag, surco vestibular y lingual.
    d = (f"M{_p((-a * .6, -v * .12))} L{_p((-a * .22, v * .06))} L{_p((a * .18, -v * .08))} L{_p((a * .6, v * .08))} "
         f"M{_p((-a * .02, -v * .02))} L{_p((-a * .08, -v * .78))} "
         f"M{_p((a * .02, 0))} L{_p((a * .14, l * .76))}")
    if f.borde == "molar3":
        d += f" M{_p((a * .4, 0))} L{_p((a * .5, -v * .7))}"
    return d


def zonas_oclusales(f):
    """Las cinco caras sobre la vista oclusal (la cruz clásica, recortada por el contorno)."""
    a, v, l = f.ancho / 2 + 2, f.hondo_v + 2, f.hondo_l + 2
    ca, cv, cl = a * .42, v * .42, l * .42
    if f.borde == "incisal":
        ca, cv, cl = a * .55, v * .22, l * .1
    return {
        "V": _p((-a, -v), (a, -v), (ca, -cv), (-ca, -cv)),
        "L": _p((-a, l), (a, l), (ca, cl), (-ca, cl)),
        "D": _p((-a, -v), (-ca, -cv), (-ca, cl), (-a, l)),
        "M": _p((a, -v), (ca, -cv), (ca, cl), (a, l)),
        "O": _p((-ca, -cv), (ca, -cv), (ca, cl), (-ca, cl)),
        # Cervical vestibular: una franja en el borde vestibular (solo se dibuja, no se toca aquí).
        "C": _p((-a, -v), (a, -v), (a, -v * .8), (-a, -v * .8)),
    }
