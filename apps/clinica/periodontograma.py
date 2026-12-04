"""Periodontograma: estructura de datos, validación y resumen.

Se guarda dentro de `Anexo.datos["periodontograma"]` como:

    {"dientes": {"16": {
        "estado": "presente" | "ausente" | "implante",
        "movilidad": 0-3 o None,
        "pronostico": "F" | "C" | "D" | "S" | None,   # Kwok y Caton: favorable, cuestionable, desfavorable, sin esperanza
        "furca": {"v": 0-3, "m": ..., "d": ..., "l": ...},   # solo las entradas que tiene ese diente
        "v": {"ps": [d, c, m], "mg": [d, c, m], "sangrado": [bool]*3, "placa": [...], "supuracion": [...]},
        "l": {...igual, por palatino / lingual...},
    }, ...}}

Cada cara tiene tres sitios en orden fijo **distal, central, mesial** (la
pantalla los da vuelta en los cuadrantes 2 y 3, donde mesial queda a la
izquierda).

Convención del margen gingival (MG): distancia del límite amelocementario
(LAC) al margen. **Positivo = recesión** (el margen está por debajo de la
LAC); **negativo = agrandamiento** (el margen está por encima). Así el nivel
de inserción clínica es NIC = PS + MG.
"""

import json

SITIOS = ("d", "c", "m")
CARAS = ("v", "l")
MEDIDAS = ("ps", "mg")
MARCAS = ("sangrado", "placa", "supuracion")
ESTADOS = ("presente", "ausente", "implante")
PRONOSTICOS = {"F": "favorable", "C": "cuestionable", "D": "desfavorable", "S": "sin esperanza"}

ORDEN_SUPERIOR = [18, 17, 16, 15, 14, 13, 12, 11, 21, 22, 23, 24, 25, 26, 27, 28]
ORDEN_INFERIOR = [48, 47, 46, 45, 44, 43, 42, 41, 31, 32, 33, 34, 35, 36, 37, 38]
DIENTES = ORDEN_SUPERIOR + ORDEN_INFERIOR

PS_MAX = 15
MG_MIN, MG_MAX = -10, 15


def furcas_de(diente):
    """Entradas de furca del diente: molares superiores V, MP, DP; inferiores V y L; 14 y 24 M y D."""
    cuadrante, pieza = divmod(diente, 10)
    if pieza >= 6:
        return ("v", "m", "d") if cuadrante in (1, 2) else ("v", "l")
    if pieza == 4 and cuadrante in (1, 2):
        return ("m", "d")
    return ()


def vacio():
    return {"dientes": {str(d): _diente_vacio(d) for d in DIENTES}}


def _diente_vacio(diente, estado="presente"):
    return {
        "estado": estado,
        "movilidad": None,
        "pronostico": None,
        "furca": {k: None for k in furcas_de(diente)},
        **{cara: {"ps": [None] * 3, "mg": [None] * 3, **{m: [False] * 3 for m in MARCAS}} for cara in CARAS},
    }


def _entero(valor, minimo, maximo, que):
    if valor in (None, ""):
        return None
    try:
        n = int(str(valor).strip())
    except (TypeError, ValueError):
        raise ValueError(f"{que}: «{valor}» no es un número entero.")
    if not minimo <= n <= maximo:
        raise ValueError(f"{que}: {n} está fuera de rango ({minimo} a {maximo}).")
    return n


def limpiar(crudo):
    """Valida el JSON que manda la pantalla y devuelve la estructura completa y normalizada.

    Lanza ValueError con un mensaje legible si algo no cuadra.
    """
    if isinstance(crudo, str):
        try:
            crudo = json.loads(crudo or "{}")
        except json.JSONDecodeError:
            raise ValueError("El periodontograma llegó dañado. Recarga la página e inténtalo de nuevo.")
    entrada = (crudo or {}).get("dientes") or {}
    if not isinstance(entrada, dict):
        raise ValueError("El periodontograma llegó dañado.")
    salida = vacio()
    for clave, d in entrada.items():
        if clave not in salida["dientes"] or not isinstance(d, dict):
            continue
        diente = int(clave)
        limpio = salida["dientes"][clave]
        estado = d.get("estado") or "presente"
        if estado not in ESTADOS:
            raise ValueError(f"Diente {diente}: estado inválido.")
        limpio["estado"] = estado
        if estado == "ausente":
            continue
        limpio["movilidad"] = _entero(d.get("movilidad"), 0, 3, f"Movilidad del {diente}")
        pron = d.get("pronostico") or None
        if pron is not None and pron not in PRONOSTICOS:
            raise ValueError(f"Diente {diente}: pronóstico inválido.")
        limpio["pronostico"] = pron
        for k in limpio["furca"]:
            limpio["furca"][k] = _entero((d.get("furca") or {}).get(k), 0, 3, f"Furca del {diente}")
        for cara in CARAS:
            datos = d.get(cara) or {}
            for i in range(3):
                ps = (datos.get("ps") or [None] * 3)[i:i + 1]
                mg = (datos.get("mg") or [None] * 3)[i:i + 1]
                limpio[cara]["ps"][i] = _entero(ps[0] if ps else None, 0, PS_MAX, f"Sondaje del {diente}")
                limpio[cara]["mg"][i] = _entero(mg[0] if mg else None, MG_MIN, MG_MAX, f"Margen del {diente}")
                for m in MARCAS:
                    valores = datos.get(m) or []
                    limpio[cara][m][i] = bool(valores[i]) if i < len(valores) else False
    return salida


def solo_estados(datos):
    """Copia vacía que conserva qué dientes están ausentes o son implantes (para el control siguiente)."""
    nuevo = vacio()
    for clave, d in ((datos or {}).get("dientes") or {}).items():
        if clave in nuevo["dientes"] and d.get("estado") in ESTADOS:
            nuevo["dientes"][clave]["estado"] = d["estado"]
    return nuevo


def desde_odontograma(registros):
    """Estructura vacía con ausentes e implantes tomados de las marcas vigentes del odontograma."""
    nuevo = vacio()
    for r in registros:
        clave = str(r.diente)
        if clave not in nuevo["dientes"]:
            continue
        if r.hallazgo == "Ausente":
            nuevo["dientes"][clave]["estado"] = "ausente"
        elif r.hallazgo == "Implante":
            nuevo["dientes"][clave]["estado"] = "implante"
    return nuevo


def tiene_medidas(datos):
    for d in ((datos or {}).get("dientes") or {}).values():
        for cara in CARAS:
            c = d.get(cara) or {}
            if any(v is not None for v in (c.get("ps") or [])) or any(c.get("sangrado") or []):
                return True
    return False


def resumen(datos):
    """Indicadores del periodontograma (solo dientes e implantes presentes)."""
    dientes = (datos or {}).get("dientes") or {}
    sitios = sangrado = placa = supuracion = 0
    ps_suma = ps_n = nic_suma = nic_n = 0
    ps_4_5 = ps_6 = 0
    nic_max = None
    afectados = set()  # dientes con NIC interproximal ≥ 1 (para la extensión)
    nic_interproximal_max = None
    presentes = implantes = 0
    movilidad = []
    furcas = []
    pronosticos = {}
    for clave in map(str, DIENTES):
        d = dientes.get(clave)
        if not d or d.get("estado") == "ausente":
            continue
        presentes += 1
        if d.get("estado") == "implante":
            implantes += 1
        if d.get("pronostico") in PRONOSTICOS:
            pronosticos.setdefault(PRONOSTICOS[d["pronostico"]], []).append(clave)
        if d.get("movilidad"):
            movilidad.append(f"{clave} (grado {d['movilidad']})")
        for k, v in (d.get("furca") or {}).items():
            if v:
                furcas.append(f"{clave}{k.upper()} (grado {v})")
        for cara in CARAS:
            c = d.get(cara) or {}
            for i in range(3):
                sitios += 1
                sangrado += bool((c.get("sangrado") or [False] * 3)[i])
                placa += bool((c.get("placa") or [False] * 3)[i])
                supuracion += bool((c.get("supuracion") or [False] * 3)[i])
                ps = (c.get("ps") or [None] * 3)[i]
                mg = (c.get("mg") or [None] * 3)[i]
                if ps is not None:
                    ps_suma += ps
                    ps_n += 1
                    ps_4_5 += 4 <= ps <= 5
                    ps_6 += ps >= 6
                    nic = ps + (mg or 0)
                    nic_suma += nic
                    nic_n += 1
                    nic_max = nic if nic_max is None else max(nic_max, nic)
                    if SITIOS[i] != "c" and d.get("estado") != "implante":
                        nic_interproximal_max = nic if nic_interproximal_max is None else max(nic_interproximal_max, nic)
                        if nic >= 1:
                            afectados.add(clave)

    def pct(n):
        return round(100 * n / sitios) if sitios else None

    naturales = presentes - implantes
    return {
        "presentes": presentes,
        "implantes": implantes,
        "sitios": sitios,
        "sangrado_pct": pct(sangrado),
        "placa_pct": pct(placa),
        "supuracion": supuracion,
        "ps_media": round(ps_suma / ps_n, 1) if ps_n else None,
        "nic_media": round(nic_suma / nic_n, 1) if nic_n else None,
        "ps_4_5": ps_4_5,
        "ps_6": ps_6,
        "nic_max": nic_max,
        "nic_interproximal_max": nic_interproximal_max,
        "dientes_nic": len(afectados),
        "dientes_nic_pct": round(100 * len(afectados) / naturales) if naturales else None,
        "estadio_sugerido": estadio_por_nic(nic_interproximal_max),
        "movilidad": movilidad,
        "furcas": furcas,
        "pronosticos": [f"{k}: {', '.join(v)}" for k, v in pronosticos.items() if k != "favorable"],
        "medido": ps_n > 0,
    }


def estadio_por_nic(nic):
    """Estadio orientativo (AAP/EFP 2017) solo por el NIC interproximal máximo.

    Es una pista: el estadio final también depende de la pérdida ósea, de los
    dientes perdidos por periodontitis y de la complejidad del caso.
    """
    if nic is None or nic < 1:
        return ""
    if nic <= 2:
        return "I"
    if nic <= 4:
        return "II"
    return "III o IV"
