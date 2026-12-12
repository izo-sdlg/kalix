"""Marcadores de fallo de los lectores; el contenido puede mencionar errores."""

PREFIJOS_ERROR_ARCHIVO = ("Error_Archivo:", "Error_Formato:", "Error_Lectura:")
PREFIJOS_ERROR_VISUAL = (
    "Error: no pude leer la pantalla:",
    "Error: no pude leer la región:",
)
ERRORES_VISUALES = frozenset({
    "Error: No pude ver la pantalla.",
    "Error: No pude capturar esa región de la pantalla.",
    "Error: el córtex de lectura no está disponible.",
    "No detecté ningún texto legible en la pantalla actual.",
    "No detecté texto legible en esa región.",
})


def es_error_archivo(contenido):
    return isinstance(contenido, str) and contenido.startswith(PREFIJOS_ERROR_ARCHIVO)


def es_error_visual(contenido):
    return isinstance(contenido, str) and (
        contenido in ERRORES_VISUALES or contenido.startswith(PREFIJOS_ERROR_VISUAL)
    )
