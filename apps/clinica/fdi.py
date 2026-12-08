"""Notación FDI de dientes y caras."""

DIENTES_PERMANENTES = [c * 10 + d for c in (1, 2, 3, 4) for d in range(1, 9)]
DIENTES_TEMPORALES = [c * 10 + d for c in (5, 6, 7, 8) for d in range(1, 6)]
DIENTES_VALIDOS = set(DIENTES_PERMANENTES) | set(DIENTES_TEMPORALES)

# O = oclusal/incisal, M = mesial, D = distal, V = vestibular, L = lingual/palatino,
# C = cervical vestibular (caries o lesión del cuello, clase V)
CARAS = {
    "O": "Oclusal / incisal",
    "M": "Mesial",
    "D": "Distal",
    "V": "Vestibular",
    "L": "Lingual / palatino",
    "C": "Cervical (vestibular)",
}


def dientes_de(denticion):
    if denticion == "temporal":
        return list(DIENTES_TEMPORALES)
    if denticion == "mixta":
        return DIENTES_PERMANENTES + DIENTES_TEMPORALES
    return list(DIENTES_PERMANENTES)


def normalizar_caras(caras):
    """'dom' -> 'MOD' en orden fijo; lanza ValueError si hay letras inválidas."""
    letras = {c for c in (caras or "").upper() if not c.isspace()}
    invalidas = letras - set(CARAS)
    if invalidas:
        raise ValueError(f"Caras inválidas: {''.join(sorted(invalidas))}")
    return "".join(c for c in "MODVLC" if c in letras)
