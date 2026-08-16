"""
Tests de quitar_palabras(): sacar el argumento de una orden hablada.

Los manejadores tienen que quedarse con lo que el usuario quiere ("la
calculadora", "excel", "la lámpara de la sala") descartando el verbo y los
artículos. La forma que había, un `texto.replace(palabra, "")` por cada
palabra a quitar, no borraba palabras sino subcadenas, y se llevaba por
delante trozos del nombre:

    "abre la calculadora"  ->  "calcudora"
    "cierra el excel"      ->  "exc"

El daño era invisible desde el código y muy visible al usarlo: KALIX
contestaba que no encontraba el programa, y el programa existía.
"""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from tests import arnes  # noqa: E402

quitar = arnes.kalix_neural.quitar_palabras


class TestNoDestrozaElNombre:
    """Los casos exactos que estaban rotos."""

    @pytest.mark.parametrize("orden,palabras,esperado", [
        ("abre la calculadora", ["abrir", "abre", "inicia", "el", "la"],
         "calculadora"),
        ("cierra el excel", ["cerrar", "cierra", "mata", "el", "la"],
         "excel"),
        ("enciende la lámpara de la sala",
         ["enciende", "prende", "apaga", "las", "los", "la", "el"],
         "lámpara de sala"),
        ("abre la papelera", ["abre", "la"], "papelera"),
        ("abre el bloc de notas", ["abre", "el", "la"], "bloc de notas"),
        ("cierra la ventana", ["cierra", "la"], "ventana"),
    ])
    def test_solo_desaparecen_las_palabras_sueltas(self, orden, palabras,
                                                   esperado):
        assert quitar(orden, palabras) == esperado


class TestFrasesLargasPrimero:
    def test_la_frase_larga_gana_a_la_corta(self):
        """
        "en spotify" tiene que consumirse entero antes de que "spotify" se
        lleve solo su mitad y deje un "en" suelto en la búsqueda.
        """
        assert quitar("pon bohemian rhapsody en spotify",
                      ["pon", "en spotify", "spotify"]) == "bohemian rhapsody"

    def test_pon_no_se_come_ponte(self):
        """
        Antes se quitaba la subcadena "pon " con un espacio detrás para
        esquivar esto. Con límites de palabra ya no hace falta el truco.
        """
        assert quitar("reproduce ponte a bailar", ["reproduce", "pon"]) == \
            "ponte a bailar"


class TestBordes:
    def test_texto_vacio(self):
        assert quitar("", ["abre"]) == ""
        assert quitar(None, ["abre"]) == ""

    def test_sin_palabras_que_quitar(self):
        assert quitar("  abre chrome  ", []) == "abre chrome"

    def test_si_no_queda_nada_devuelve_cadena_vacia(self):
        assert quitar("abre la", ["abre", "la"]) == ""

    def test_colapsa_los_huecos(self):
        assert quitar("abre    la    calculadora", ["abre", "la"]) == \
            "calculadora"

    def test_respeta_los_acentos_y_la_eñe(self):
        assert quitar("apaga la lámpara del niño", ["apaga", "la"]) == \
            "lámpara del niño"
