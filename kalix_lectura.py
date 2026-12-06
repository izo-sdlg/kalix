"""Marcadores de fallo de los lectores; el contenido puede mencionar errores."""

PREFIJOS_ERROR_ARCHIVO = ("Error_Archivo:", "Error_Formato:", "Error_Lectura:")
ERRORES_VISUALES = frozenset({
    "Error: No pude ver la pantalla.",
    "Error: No pude capturar esa región de la pantalla.",
    "Error: el córtex de lectura no está disponible.",
    "No detecté ningún texto legible en la pantalla actual.",
    "No detecté texto legible en esa región.",
})


def es_error_archivo(contenido):
    return contenido.startswith(PREFIJOS_ERROR_ARCHIVO)


def es_error_visual(contenido):
    return contenido in ERRORES_VISUALES
