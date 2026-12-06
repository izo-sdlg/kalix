"""
Inventario de las ramas del despachador de KALIX (Paso 1).

Lee kalix_neural.py con el módulo ast y saca, para cada rama de los dos
despachadores, el rango de líneas de su cuerpo y las frases literales de
su condición.

El rango de líneas es lo que permite al arnés identificar qué rama se
ejecutó. El identificador se deriva de la primera frase de la condición,
así que es estable mientras la frase no cambie — y sobrevive al Paso 2,
cuando las líneas se muevan.

Regenerar tras tocar el despachador:

    venv\\Scripts\\python.exe tests/inventario.py
"""
import ast
import json
import re
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
ORIGEN = RAIZ / "kalix_neural.py"
DESTINO = Path(__file__).parent / "inventario_intenciones.json"

# _despachar_modulos_nuevos ya no está: sus 49 ramas viven en el registro
# de intenciones desde el Paso 2. Solo queda una cascada por migrar.
DESPACHADORES = ("procesar_comando",)

# Ramas cuya condición no tiene literales de los que sacar un nombre.
# La clave es la primera línea del cuerpo.
# Las anotaciones se indexan por un fragmento distintivo del TEXTO de la
# condición, no por número de línea. La primera versión usaba líneas y se
# rompió entera en cuanto el Paso 2 empezó a mover código: basta insertar
# un método arriba para que todas las claves apunten a otro sitio, y el
# inventario pasa a mentir en silencio. El texto de la condición, en
# cambio, viaja con la rama.

# Con literales en la condición, pero el nombre derivado engaña: el slug
# sale de la primera cadena que encuentra el recorrido del AST, que no
# siempre es la que describe la intención.
NOMBRES_MANUALES = {
    "patron_correo": "enviar_correo",
    "t.startswith(prefijo)": "control_de_ventana",  # enfoca/minimiza/cierra la ventana de X
    "self.simplificador.activa": "simplificador_en_curso",
    "comandos_archivo": "leer_o_abrir_archivo",
    "'archivo' not in t": "resume_texto",          # salía "archivo"
    "['agend', 'macro']": "agendar_macro",         # salía "agend"
    "['ver', 'macro']": "ver_macros",              # salía "ver"
    "['elimina', 'macro']": "eliminar_macro",      # salía "elimina"
    "['cerrar', 'cierra', 'mata']": "cerrar_programa",   # salía "cerrar"
    "('abre', 'abrir', 'inicia')": "abrir_programa",     # salía "abre"
    "('enciende', 'prende', 'apaga')": "iot_dispositivo",  # salía "enciende"
    # El apagado de emergencia dejó de tener las frases dentro del `if`:
    # ahora vive en FRASES_DE_APAGADO y se compara sin tildes. Sin esta
    # entrada el inventario le pone un nombre por número de línea y el
    # golden deja de reconocerlo.
    "_es_apagado_de_emergencia": "apagate",
    # La palabra clave se elimina antes de la compuerta. Conservamos el
    # identificador histórico al comparar frases sin prefijo y sin tildes.
    "despierta|vuelve a escuchar|activate": "kalix_despierta",
    "deja de escuchar|modo silencio|suspender escucha": "deja_de_escuchar",
}

# Fontanería, no intenciones. Se excluyen porque falsean la identificación:
# son cuerpos de una o dos líneas que se ejecutan casi siempre, así que por
# "rango más estrecho" le ganarían a la rama de verdad.
EXCLUIDAS = (
    # Quita el nombre de KALIX del principio de la frase. Antes la palabra
    # estaba quemada ("kalix "); ahora sale del Panel de Control, y la
    # condición cambió de forma. Sigue siendo fontanería: si no se excluye,
    # el arnés la cuenta como una rama más y se lleva las frases que solo
    # pasan por ella de camino a otro sitio.
    "nombre and texto_lower.startswith(nombre + ' ')",
    "intencion",                         # consulta al registro
)

# Envoltorios: no son intenciones, pero dentro llevan intenciones anidadas
# que sí lo son. En vez de registrarlos, se entra en su cuerpo.
# Sin esto, las dos intenciones del modo silencio quedarían invisibles.
TRANSPARENTES = (
    "origen == 'voz'",
    "self.modo_silencio",
)


def _literales(nodo):
    return [n.value for n in ast.walk(nodo)
            if isinstance(n, ast.Constant) and isinstance(n.value, str)]


def _slug(texto):
    t = texto.lower().strip()
    for origen, destino in (("áàä", "a"), ("éèë", "e"), ("íìï", "i"),
                            ("óòö", "o"), ("úùü", "u"), ("ñ", "n")):
        t = re.sub(f"[{origen}]", destino, t)
    t = re.sub(r"[^a-z0-9]+", "_", t)
    return t.strip("_")[:40]


def _rango(cuerpo):
    ini = min(n.lineno for n in cuerpo)
    fin = max(getattr(n, "end_lineno", n.lineno) for n in cuerpo)
    return ini, fin


def _recoger(sentencias, funcion, salida):
    """
    Recoge las ramas de primer nivel de un despachador.

    Los if anidados dentro del cuerpo de una rama no son ramas del
    despachador: son detalle interno de esa rama (elegir entre subir y
    bajar el volumen, por ejemplo).
    """
    for sentencia in sentencias:
        # El control de ventanas no es un `if` suelto: es un `for` sobre
        # (prefijo, método) con un `if t.startswith(prefijo)` dentro. Sigue
        # siendo una rama del despachador, así que hay que entrar a buscarla.
        # Sin esto quedaba fuera del inventario y el golden anotaba sus
        # frases como si cayeran al chat con la IA.
        if isinstance(sentencia, ast.For):
            _recoger(sentencia.body, funcion, salida)
            continue

        if not isinstance(sentencia, ast.If):
            continue
        nodo = sentencia
        while True:
            ini, fin = _rango(nodo.body)
            condicion = ast.unparse(nodo.test)

            if condicion in TRANSPARENTES:
                _recoger(nodo.body, funcion, salida)
            elif condicion not in EXCLUIDAS:
                _registrar(nodo, condicion, ini, fin, funcion, salida)

            if len(nodo.orelse) == 1 and isinstance(nodo.orelse[0], ast.If):
                nodo = nodo.orelse[0]  # un elif
                continue
            break


def _registrar(nodo, condicion, ini, fin, funcion, salida):
    frases = [f for f in _literales(nodo.test) if len(f) > 2]

    manual = next(
        (nombre for clave, nombre in NOMBRES_MANUALES.items() if clave in condicion),
        None)
    identificador = manual or (
        _slug(frases[0]) if frases else f"rama_l{nodo.test.lineno}")

    salida.append({
        "id": identificador,
        "funcion": funcion,
        "linea_condicion": nodo.test.lineno,
        "cuerpo_ini": ini,
        "cuerpo_fin": fin,
        "frases": frases[:8],
        "n_frases": len(frases),
    })


def construir():
    arbol = ast.parse(ORIGEN.read_text(encoding="utf-8"))
    ramas = []
    for clase in (n for n in arbol.body if isinstance(n, ast.ClassDef)):
        for funcion in (n for n in clase.body if isinstance(n, ast.FunctionDef)):
            if funcion.name in DESPACHADORES:
                _recoger(funcion.body, funcion.name, ramas)
    ramas.sort(key=lambda r: r["cuerpo_ini"])
    return ramas


def comprobar(ramas):
    """Devuelve la lista de problemas que harían inservible el inventario."""
    problemas = []

    for a, b in zip(ramas, ramas[1:]):
        if a["funcion"] == b["funcion"] and a["cuerpo_fin"] >= b["cuerpo_ini"]:
            problemas.append(
                f"rangos solapados: {a['id']} y {b['id']}")

    vistos = {}
    for rama in ramas:
        vistos.setdefault(rama["id"], []).append(rama["cuerpo_ini"])
    for identificador, lineas in vistos.items():
        if len(lineas) > 1:
            problemas.append(f"id duplicado '{identificador}' en {lineas}")

    return problemas


if __name__ == "__main__":
    ramas = construir()
    problemas = comprobar(ramas)

    print(f"Ramas encontradas: {len(ramas)}")
    for despachador in DESPACHADORES:
        print(f"  {despachador}: "
              f"{sum(1 for r in ramas if r['funcion'] == despachador)}")

    if problemas:
        print("\nPROBLEMAS:")
        for p in problemas:
            print(f"  - {p}")
        raise SystemExit(1)

    DESTINO.write_text(
        json.dumps(ramas, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\nInventario escrito en {DESTINO.relative_to(RAIZ)}")
