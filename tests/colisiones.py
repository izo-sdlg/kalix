"""
Informe de colisiones del registro de intenciones (Paso 2).

Lista las frases del corpus que más de una intención reclama. En el
despachador original estos casos existían igual, pero se resolvían en
silencio por número de línea: la rama escrita más arriba ganaba y la otra
quedaba muerta sin que nadie se enterara.

    venv\\Scripts\\python.exe tests/colisiones.py

Que una frase aparezca aquí no significa que esté mal: "apaga el equipo"
y "apagar sistema" pueden solaparse a propósito. Significa que el desempate
lo está decidiendo la prioridad, y conviene que sea a sabiendas.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from tests import arnes                    # noqa: E402
from tests.generar_golden import leer_corpus  # noqa: E402


def informe():
    despachador = arnes.nuevo_despachador()
    registro = despachador.registro
    frases = leer_corpus()
    return registro, frases, registro.colisiones(frases)


if __name__ == "__main__":
    registro, frases, colisiones = informe()

    print(f"Intenciones en el registro: {len(registro)}")
    print(f"Frases del corpus:          {len(frases)}")
    print(f"Colisiones:                 {len(colisiones)}")

    if not colisiones:
        print("\nNinguna frase del corpus es reclamada por dos intenciones.")
        raise SystemExit(0)

    print()
    for frase, ids in colisiones:
        print(f"  {frase!r}")
        print(f"      atiende:        {ids[0]}")
        print(f"      también casaba: {', '.join(ids[1:])}")
        print()
