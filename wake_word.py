"""Reconocimiento textual de la llamada opcional «Hey Kalix»."""
import re

_LLAMADA_KALIX = re.compile(
    r"^\s*[¿¡\"'«]*\s*(?:hey|ey)\s*[,;:]?\s+(?:kalix|c[aá]l[iy]x)"
    r"(?=$|[\s.,;:!?…»\"'])", re.IGNORECASE)


def separar_llamada_kalix(texto):
    """Reconoce solo la llamada al comienzo; conserva literalmente la orden.

    Calix/Cálix/Calyx son grafías observadas de la misma pronunciación.
    No se usan similitud difusa ni coincidencias dentro del dictado
    (p. ej. «escribe Hey Kalix»).
    """
    coincidencia = _LLAMADA_KALIX.match(texto or "")
    if coincidencia is None:
        return False, texto
    return True, texto[coincidencia.end():].lstrip(" \t\r\n.,;:!?…»\"'")


def normalizar_nombre_para_eco(texto):
    """Equipara grafías del nombre solo para contrastar una llamada con TTS."""
    return re.sub(r"\b(?:kalix|c[aá]l[iy]x)\b", "kalix", texto, flags=re.IGNORECASE)
