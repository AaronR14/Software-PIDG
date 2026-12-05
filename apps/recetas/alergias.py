"""Alergias del paciente al recetar, y aviso si un medicamento parece chocar con ellas.

El aviso es una ayuda, no un sistema de interacciones: compara el texto de la
alergia con el nombre del medicamento y con algunas familias comunes en
odontología (penicilinas, AINE, macrólidos…). Siempre manda lo que el
odontólogo revisa con el paciente.
"""

import unicodedata

from apps.clinica.models import Antecedentes, leer_si_no


def _normal(texto):
    texto = unicodedata.normalize("NFKD", str(texto or "").lower())
    return "".join(c for c in texto if not unicodedata.combining(c))


# Si la alergia menciona alguna clave de la izquierda, se avisa con los medicamentos que contienen las de la derecha.
FAMILIAS = [
    (("penicilin", "amoxicilin", "ampicilin", "betalactam", "beta-lactam", "betalactamico"),
     ("penicilin", "amoxicilin", "ampicilin", "oxacilin", "dicloxacilin", "cefalexin", "cefadroxil", "cefuroxim")),
    (("cefalospor", "cefalexin", "cefadroxil"), ("cef",)),
    (("aine", "antiinflamator", "anti-inflamator", "ibuprofen", "aspirin", "acido acetilsalicilico", "diclofenac",
      "ketorolac", "naproxen", "nimesulid", "meloxicam"),
     ("ibuprofen", "diclofenac", "ketorolac", "naproxen", "nimesulid", "aspirin", "acetilsalicilic", "meloxicam",
      "piroxicam", "ketoprofen", "dipirona", "metamizol", "celecoxib", "etoricoxib")),
    (("dipirona", "metamizol"), ("dipirona", "metamizol")),
    (("macrolid", "eritromicin", "azitromicin", "claritromicin"), ("eritromicin", "azitromicin", "claritromicin")),
    (("clindamicin", "lincosamid"), ("clindamicin", "lincomicin")),
    (("metronidazol", "tinidazol"), ("metronidazol", "tinidazol")),
    (("sulfa", "sulfonamid", "trimetoprim"), ("sulfametox", "trimetoprim", "sulfa")),
    (("acetaminofen", "paracetamol"), ("acetaminofen", "paracetamol")),
    (("quinolon", "ciprofloxacin", "levofloxacin"), ("floxacin",)),
    (("tetraciclin", "doxiciclin", "minociclin"), ("ciclin",)),
    (("clorhexidin",), ("clorhexidin",)),
]

PALABRAS_VACIAS = {"alergia", "alergico", "alergica", "medicamentos", "medicamento", "algunos", "comida", "alimentos",
                   "polen", "polvo", "latex", "niega", "ninguna", "tabletas", "capsulas"}


def alergias_de(paciente):
    """('si' | 'no' | '', detalle) según los antecedentes vigentes del paciente."""
    antecedentes = Antecedentes.vigentes_de(paciente)
    if not antecedentes:
        return "", ""
    return leer_si_no(antecedentes.datos, "alergias")


def resumen_alergias(paciente):
    estado, detalle = alergias_de(paciente)
    if estado == "si":
        return f"Sí: {detalle}" if detalle else "Sí (sin detalle)"
    if estado == "no":
        return "No refiere alergias"
    return "Sin dato en la ficha"


def medicamentos_actuales(paciente):
    antecedentes = Antecedentes.vigentes_de(paciente)
    return str((antecedentes.datos if antecedentes else {}).get("medicamentos") or "").strip()


def choques(detalle, medicamentos):
    """[(medicamento, motivo)] de los medicamentos que podrían chocar con la alergia descrita."""
    alergia = _normal(detalle)
    if not alergia:
        return []
    salida = []
    for med in medicamentos:
        nombre = _normal(med)
        motivo = None
        for claves, contenidos in FAMILIAS:
            if any(c in alergia for c in claves) and any(c in nombre for c in contenidos):
                motivo = "misma familia que la alergia registrada"
                break
        if not motivo:
            palabras = {p.strip(".,;:()") for p in alergia.split()}
            if any(len(p) >= 5 and p not in PALABRAS_VACIAS and p in nombre for p in palabras):
                motivo = "coincide con la alergia registrada"
        if motivo:
            salida.append((med, motivo))
    return salida
