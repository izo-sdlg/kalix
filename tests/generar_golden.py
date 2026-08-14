"""
Genera la foto del comportamiento actual del despachador (Paso 1).

Pasa cada frase de corpus.txt por procesar_comando() sin ejecutar nada y
anota a qué rama cae. El resultado, golden_intenciones.json, es lo que el
test de regresión comparará después del refactor del Paso 2.

    venv\\Scripts\\python.exe tests/generar_golden.py

IMPORTANTE: el golden recoge el comportamiento REAL de hoy, bugs
incluidos. No lo edites a mano para que diga lo que debería pasar. La
forma correcta de cambiar un destino es arreglar el despachador y
regenerar, revisando que el diff sea exactamente el que buscabas.
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from tests import arnes  # noqa: E402

AQUI = Path(__file__).parent
CORPUS = AQUI / "corpus.txt"
GOLDEN = AQUI / "golden_intenciones.json"


def leer_corpus(ruta=CORPUS):
    frases = []
    for linea in ruta.read_text(encoding="utf-8").splitlines():
        linea = linea.strip()
        if linea and not linea.startswith("#"):
            frases.append(linea)
    return frases


def comprobar_inventario_al_dia():
    """
    El inventario guarda números de línea, así que basta editar cualquier
    cosa por encima del despachador para que apunte al sitio equivocado.
    Cuando eso pasa, el golden no falla: se genera entero y mal, con todas
    las frases cayendo en la rama que ocupe ahora ese rango.

    Es un error fácil de cometer -pasó durante la migración del Paso 2- y
    silencioso, así que aquí se corta antes de escribir nada.
    """
    from tests import inventario as modulo_inventario

    if modulo_inventario.construir() != arnes.cargar_inventario():
        raise SystemExit(
            "El inventario no corresponde al despachador actual.\n"
            "Regenéralo ANTES de generar el golden:\n"
            "    venv\\Scripts\\python.exe tests/inventario.py")


def generar():
    comprobar_inventario_al_dia()
    inventario = arnes.cargar_inventario()
    frases = leer_corpus()

    golden = {}
    for frase in frases:
        rama, _ = arnes.clasificar(frase, inventario)
        golden[frase] = rama

    return golden, inventario, frases


if __name__ == "__main__":
    golden, inventario, frases = generar()

    previo = {}
    if GOLDEN.exists():
        previo = json.loads(GOLDEN.read_text(encoding="utf-8"))

    GOLDEN.write_text(
        json.dumps(golden, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"Frases en el corpus: {len(frases)}")
    print(f"Golden escrito en {GOLDEN.name}")

    # --- Qué cambió respecto a la foto anterior ---
    if previo:
        cambios = [(f, previo.get(f), golden[f])
                   for f in golden if f in previo and previo[f] != golden[f]]
        nuevas = [f for f in golden if f not in previo]
        if cambios:
            print(f"\nCAMBIOS DE DESTINO ({len(cambios)}):")
            for frase, antes, ahora in cambios:
                print(f"  {frase!r}\n      {antes} -> {ahora}")
        if nuevas:
            print(f"\nFrases nuevas ({len(nuevas)}):")
            for frase in nuevas:
                print(f"  {frase!r} -> {golden[frase]}")
        if not cambios and not nuevas:
            print("\nSin cambios respecto a la foto anterior.")

    # --- Cobertura ---
    alcanzadas = {r for r in golden.values() if r != arnes.CHAT_IA}
    todas = arnes.ids_conocidos(inventario)
    huerfanas = sorted(todas - alcanzadas)

    print(f"\nCobertura: {len(alcanzadas)}/{len(todas)} intenciones alcanzadas "
          f"por alguna frase del corpus")
    print(f"Frases que caen al chat con la IA: "
          f"{sum(1 for v in golden.values() if v == arnes.CHAT_IA)}")

    if huerfanas:
        print(f"\nIntenciones sin ninguna frase que las alcance ({len(huerfanas)}):")
        for identificador in huerfanas:
            rama = next((r for r in inventario if r["id"] == identificador), None)
            frases = rama["frases"] if rama else []
            ejemplo = frases[0] if frases else "(sin literal)"
            print(f"  {identificador:<36} p.ej. {ejemplo!r}")
