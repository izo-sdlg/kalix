"""
Paletas de KALIX.

Fuente única de color para la ventana, el espectro y el Panel de Control.
La estructura es siempre la misma; lo único que cambia entre paletas son
los dos colores vivos y el tono del cristal:

    senal    -> lo que está pasando AHORA (escuchando, ejecutando, valores al límite)
    mate     -> superficie del Panel de Control (nunca negro: lleva el tinte
                de la paleta, para que no se sienta una ventana ajena)
    segundo  -> la voz de KALIX (cuando habla, cuando responde)
    vidrio   -> el RGB base de los paneles translúcidos
    lienzo   -> el fondo sólido de la ventana, por debajo del papel tapiz

Regla que se respeta en toda la interfaz: 'senal' no se usa de adorno.
Si algo está pintado con el color de señal, es porque está vivo.
"""

PALETAS = {
    "nacar": {
        "etiqueta": "Nácar — tinta, lavanda y perla",
        "senal": "#a4c8ff", "segundo": "#efb6ce",
        "vidrio": (25, 28, 50), "lienzo": "#0f1022",
        "texto": "#f2effb", "texto_tenue": "#a5abc5",
        "texto_tenue_solido": "#a5abc5", "mate": "#191c32",
        "superficie": "#242941", "riel_fondo": "#13152a",
        "borde": "#373e5b", "clara": False,
    },
    "glaciar": {
        "etiqueta": "Glaciar — papel y azul mineral",
        "senal": "#3663b9", "segundo": "#a35b91",
        "vidrio": (252, 253, 255), "lienzo": "#edf2f8",
        "texto": "#25354b", "texto_tenue": "#637793",
        "texto_tenue_solido": "#637793", "mate": "#fcfdff",
        "superficie": "#dde6f2", "riel_fondo": "#e5edf6",
        "borde": "#becde0", "clara": True,
    },
    "kalix": {
        "etiqueta": "Kalix — cian y malva",
        "senal": "#00ffcc",
        "segundo": "#cba6f7",
        "vidrio": (20, 20, 32),
        "lienzo": "#0b0b12",
        "texto": "#e8e6f0",
        "texto_tenue": "rgba(232, 230, 240, 0.55)",
        "texto_tenue_solido": "#8e8ea8",
        "mate": "#17171f",
        "superficie": "#1f1f2b",
        "riel_fondo": "#131319",
    },
    "fosforo": {
        "etiqueta": "Fósforo — ámbar de noche",
        "senal": "#ffb454",
        "segundo": "#ff8f6b",
        "vidrio": (30, 23, 14),
        "lienzo": "#100c08",
        "texto": "#f0e8dc",
        "texto_tenue": "rgba(240, 232, 220, 0.55)",
        "texto_tenue_solido": "#a89880",
        "mate": "#1d1811",
        "superficie": "#271f15",
        "riel_fondo": "#17130d",
    },
    "hielo": {
        "etiqueta": "Hielo — azules serenos",
        "senal": "#7ee7ff",
        "segundo": "#89b4fa",
        "vidrio": (14, 24, 36),
        "lienzo": "#070d14",
        "texto": "#e4edf5",
        "texto_tenue": "rgba(228, 237, 245, 0.55)",
        "texto_tenue_solido": "#8fa3b8",
        "mate": "#131c26",
        "superficie": "#1a2634",
        "riel_fondo": "#0f1720",
    },
    "nebula": {
        "etiqueta": "Nébula — rosa y violeta",
        "senal": "#f38ba8",
        "segundo": "#cba6f7",
        "vidrio": (28, 16, 28),
        "lienzo": "#120a12",
        "texto": "#f0e6f2",
        "texto_tenue": "rgba(240, 230, 242, 0.55)",
        "texto_tenue_solido": "#a08ea0",
        "mate": "#1e1620",
        "superficie": "#281e2b",
        "riel_fondo": "#18121a",
    },
}

POR_DEFECTO = "nacar"


def obtener(nombre):
    """Devuelve la paleta pedida; si el nombre no existe, la de fábrica."""
    return PALETAS.get(nombre or "", PALETAS[POR_DEFECTO])


def listar():
    """[(clave, etiqueta), ...] para llenar el desplegable del Panel de Control."""
    return [(clave, datos["etiqueta"]) for clave, datos in PALETAS.items()]


def rgba(color_hex, alfa=1.0):
    """'#rrggbb' + alfa -> 'rgba(r, g, b, a)' listo para una hoja de estilos Qt."""
    color_hex = (color_hex or "#000000").lstrip("#")
    if len(color_hex) == 3:
        color_hex = "".join(c * 2 for c in color_hex)
    try:
        r = int(color_hex[0:2], 16)
        g = int(color_hex[2:4], 16)
        b = int(color_hex[4:6], 16)
    except ValueError:
        r = g = b = 0
    return f"rgba({r}, {g}, {b}, {alfa})"


def vidrio_rgba(paleta, alfa=0.62):
    """El cristal de los paneles, con la opacidad que elija el usuario."""
    r, g, b = paleta.get("vidrio", (20, 20, 32))
    return f"rgba({r}, {g}, {b}, {alfa})"


FORMAS_ESPECTRO = [
    ("enjambre", "Enjambre — nube de partículas en profundidad"),
    ("aro", "Aro — una línea que se deforma"),
    ("nucleo", "Núcleo — barras que salen del anillo"),
    ("dial", "Dial — arcos de vitales alrededor"),
    ("vector", "Vectorscopio — trazo con estela"),
]
