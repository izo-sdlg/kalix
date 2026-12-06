"""
Test de caracterización del despachador de KALIX (Paso 1).

No comprueba que KALIX haga lo correcto: comprueba que siga haciendo
exactamente lo mismo que hacía cuando se tomó la foto. Esa distinción es
el motivo de que exista.

Antes del Paso 2 hay 98 ramas repartidas entre dos despachadores, sin
tests, donde el orden de las líneas decide el comportamiento. Cualquier
refactor a ciegas rompe frases en silencio y solo se descubre hablándole
a KALIX semanas después. Con esta foto, romper una frase falla aquí.

Cuando el destino de una frase cambia a propósito:

    venv\\Scripts\\python.exe tests/generar_golden.py

y se revisa el diff que imprime. Si el cambio es el que buscabas, se
comitea el golden junto al cambio de código.

    venv\\Scripts\\python.exe -m pytest tests/ -q
"""
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from tests import arnes  # noqa: E402

AQUI = Path(__file__).parent
GOLDEN = AQUI / "golden_intenciones.json"

# Intenciones que solo se alcanzan con estado previo (modo silencio
# activo, un simplificador a medias) o que hoy son inalcanzables por un
# bug conocido. Se listan a propósito: si alguna deja de estar aquí, es
# que el corpus mejoró o que el bug se arregló, y conviene enterarse.
SIN_COBERTURA_CONOCIDA = {
    "kalix_despierta",         # requiere modo_silencio = True
    "simplificador_en_curso",  # requiere una guía de tarea en curso
    # Las cinco de gestos llevan solo_gesto=True: son INALCANZABLES por
    # texto a propósito, y entran por Registro.por_id() desde el intérprete
    # de gestos. Que no tengan frase no es un hueco del corpus; que la
    # tuvieran sería el fallo, porque decir "para" o "haz clic" en mitad de
    # una frase dispararía el gesto.
    "gesto_clic",
    "gesto_parar",
    "gesto_colocar_ventana",
    "gesto_pestana_siguiente",
    "gesto_pestana_anterior",
}


@pytest.fixture(scope="session")
def inventario():
    return arnes.cargar_inventario()


@pytest.fixture(scope="session")
def golden():
    if not GOLDEN.exists():
        pytest.fail(
            "Falta golden_intenciones.json. Genéralo con:\n"
            "    venv\\Scripts\\python.exe tests/generar_golden.py")
    return json.loads(GOLDEN.read_text(encoding="utf-8"))


def _casos():
    """Las frases del golden, como casos individuales de pytest."""
    if not GOLDEN.exists():
        return []
    return sorted(json.loads(GOLDEN.read_text(encoding="utf-8")).items())


@pytest.mark.parametrize("frase,esperada", _casos(), ids=lambda v: v[:38])
def test_la_frase_cae_en_la_misma_rama(frase, esperada, inventario):
    obtenida, _ = arnes.clasificar(frase, inventario)
    assert obtenida == esperada, (
        f"\n  Frase:    {frase!r}"
        f"\n  Iba a:    {esperada}"
        f"\n  Ahora va: {obtenida}"
        f"\n\n  Si el cambio es intencionado, regenera el golden:"
        f"\n      venv\\Scripts\\python.exe tests/generar_golden.py")


def test_el_inventario_no_tiene_ramas_ambiguas(inventario):
    """
    Dos ramas no pueden ocupar el mismo rango de líneas: si lo hicieran,
    la identificación por trazado sería una moneda al aire y el golden
    entero dejaría de significar nada.
    """
    from tests import inventario as modulo_inventario

    problemas = modulo_inventario.comprobar(inventario)
    assert not problemas, "Inventario inconsistente:\n  " + "\n  ".join(problemas)


def test_el_inventario_esta_al_dia(inventario):
    """
    El inventario guarda números de línea, así que se queda obsoleto en
    cuanto se toca el despachador. Este test avisa antes de que el golden
    empiece a mentir.
    """
    from tests import inventario as modulo_inventario

    actual = modulo_inventario.construir()
    assert actual == inventario, (
        "El inventario no corresponde al despachador actual. Regenéralo:\n"
        "    venv\\Scripts\\python.exe tests/inventario.py\n"
        "y vuelve a generar el golden después.")


def test_la_cobertura_no_empeora(golden, inventario):
    """
    Cada intención debería tener al menos una frase que la alcance. Las
    que no, están listadas arriba con su motivo; si aparece una nueva,
    es que el corpus se quedó corto o que una rama se volvió inalcanzable.
    """
    alcanzadas = {r for r in golden.values() if r != arnes.CHAT_IA}
    todas = arnes.ids_conocidos(inventario)
    huerfanas = todas - alcanzadas - SIN_COBERTURA_CONOCIDA

    assert not huerfanas, (
        "Intenciones que ninguna frase del corpus alcanza: "
        f"{sorted(huerfanas)}\n"
        "Añade una frase en tests/corpus.txt y regenera el golden.")
