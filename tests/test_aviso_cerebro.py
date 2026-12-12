"""
Tests del aviso en voz cuando contesta un cerebro que no es el que se pidió.

Nace de un fallo real y caro de diagnosticar: Gemini agotó su cuota
diaria -20 peticiones en el nivel gratuito-, la cadena de respaldo le pasó
las preguntas a Ollama con phi3, y las respuestas siguieron llegando sin
error. Durante tres rondas se estuvo culpando a la personalidad elegida
de no notarse, cuando lo que pasaba es que quien contestaba era un modelo
mucho más pequeño que obedece el tono a medias.

Lo que se prueba aquí es sobre todo CUÁNDO se calla. Un aviso que suena en
cada respuesta durante todo un día no es un aviso: es ruido que se aprende
a ignorar, y se ignorará también el día que diga algo nuevo.
"""
import sys
import types
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from tests import arnes  # noqa: E402


@pytest.fixture
def kalix():
    """Despachador con un router doble que solo sabe quién es local."""
    despachador = arnes.nuevo_despachador()
    despachador.brain = types.SimpleNamespace(
        PROVEEDORES_LOCALES=frozenset({"ollama"}))
    despachador._cerebro_degradado = None
    return despachador


class TestCuandoSeCalla:
    def test_si_contesta_el_que_se_pidio_no_dice_nada(self, kalix):
        assert kalix._aviso_de_cerebro("agy_cli", "agy_cli") == ""

    def test_sin_saber_quien_contesto_no_inventa(self, kalix):
        """
        `ultimo_proveedor` es None hasta la primera respuesta, y también
        si el router es una versión anterior. Callar es lo correcto:
        avisar de un respaldo que no ha pasado es peor que no avisar.
        """
        assert kalix._aviso_de_cerebro("agy_cli", None) == ""

    def test_no_repite_el_aviso_en_cada_respuesta(self, kalix):
        """
        El caso que hace que el aviso valga la pena o sea insufrible: una
        cuota agotada dura hasta el día siguiente y por medio hay decenas
        de preguntas.
        """
        primero = kalix._aviso_de_cerebro("agy_cli", "ollama")
        assert primero
        for _ in range(5):
            assert kalix._aviso_de_cerebro("agy_cli", "ollama") == ""


class TestQueDice:
    def test_al_caer_a_local_explica_que_se_notara_menos(self, kalix):
        aviso = kalix._aviso_de_cerebro("agy_cli", "ollama")
        assert "Antigravity" in aviso
        assert "cerebro local" in aviso
        # Lo que de verdad le interesa a quien eligió una personalidad.
        assert "personalidad" in aviso

    def test_no_dice_ollama_en_voz_alta(self, kalix):
        """La marca no le dice nada a nadie; que es el de casa, sí."""
        assert "ollama" not in kalix._aviso_de_cerebro("agy_cli", "ollama").lower()

    def test_de_local_a_nube_no_menciona_la_personalidad(self, kalix):
        """
        Antigravity sirve modelos grandes: el tono se respeta igual. Meter
        aquí la advertencia de "se notará menos" sería mentir.
        """
        aviso = kalix._aviso_de_cerebro("ollama", "agy_cli")
        assert "Antigravity" in aviso
        assert "personalidad" not in aviso


class TestLaVuelta:
    def test_avisa_cuando_el_titular_vuelve(self, kalix):
        """
        Sin esto, quien oyó "te responde el cerebro local" no se entera de
        cuándo dejó de ser verdad, y sigue desconfiando de respuestas que
        ya son buenas.
        """
        kalix._aviso_de_cerebro("agy_cli", "ollama")
        vuelta = kalix._aviso_de_cerebro("agy_cli", "agy_cli")
        assert "Antigravity" in vuelta
        assert "normalidad" in vuelta

    def test_la_vuelta_tampoco_se_repite(self, kalix):
        kalix._aviso_de_cerebro("agy_cli", "ollama")
        assert kalix._aviso_de_cerebro("agy_cli", "agy_cli")
        assert kalix._aviso_de_cerebro("agy_cli", "agy_cli") == ""

    def test_un_respaldo_distinto_si_vuelve_a_avisar(self, kalix):
        """Cambiar de un respaldo a otro son dos noticias distintas."""
        assert kalix._aviso_de_cerebro("agy_cli", "respaldo_remoto")
        assert kalix._aviso_de_cerebro("agy_cli", "ollama")
