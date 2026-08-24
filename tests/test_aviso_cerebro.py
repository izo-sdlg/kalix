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
        assert kalix._aviso_de_cerebro("gemini", "gemini") == ""

    def test_sin_saber_quien_contesto_no_inventa(self, kalix):
        """
        `ultimo_proveedor` es None hasta la primera respuesta, y también
        si el router es una versión anterior. Callar es lo correcto:
        avisar de un respaldo que no ha pasado es peor que no avisar.
        """
        assert kalix._aviso_de_cerebro("gemini", None) == ""

    def test_no_repite_el_aviso_en_cada_respuesta(self, kalix):
        """
        El caso que hace que el aviso valga la pena o sea insufrible: una
        cuota agotada dura hasta el día siguiente y por medio hay decenas
        de preguntas.
        """
        primero = kalix._aviso_de_cerebro("gemini", "ollama")
        assert primero
        for _ in range(5):
            assert kalix._aviso_de_cerebro("gemini", "ollama") == ""


class TestQueDice:
    def test_al_caer_a_local_explica_que_se_notara_menos(self, kalix):
        aviso = kalix._aviso_de_cerebro("gemini", "ollama")
        assert "Gemini" in aviso
        assert "cerebro local" in aviso
        # Lo que de verdad le interesa a quien eligió una personalidad.
        assert "personalidad" in aviso

    def test_no_dice_ollama_en_voz_alta(self, kalix):
        """La marca no le dice nada a nadie; que es el de casa, sí."""
        assert "ollama" not in kalix._aviso_de_cerebro("gemini", "ollama").lower()

    def test_de_nube_a_nube_no_menciona_la_personalidad(self, kalix):
        """
        OpenRouter sirve modelos grandes: el tono se respeta igual. Meter
        aquí la advertencia de "se notará menos" sería mentir.
        """
        aviso = kalix._aviso_de_cerebro("gemini", "openrouter")
        assert "OpenRouter" in aviso
        assert "personalidad" not in aviso


class TestLaVuelta:
    def test_avisa_cuando_el_titular_vuelve(self, kalix):
        """
        Sin esto, quien oyó "te responde el cerebro local" no se entera de
        cuándo dejó de ser verdad, y sigue desconfiando de respuestas que
        ya son buenas.
        """
        kalix._aviso_de_cerebro("gemini", "ollama")
        vuelta = kalix._aviso_de_cerebro("gemini", "gemini")
        assert "Gemini" in vuelta
        assert "normalidad" in vuelta

    def test_la_vuelta_tampoco_se_repite(self, kalix):
        kalix._aviso_de_cerebro("gemini", "ollama")
        assert kalix._aviso_de_cerebro("gemini", "gemini")
        assert kalix._aviso_de_cerebro("gemini", "gemini") == ""

    def test_un_respaldo_distinto_si_vuelve_a_avisar(self, kalix):
        """Caer a OpenRouter y luego a local son dos noticias distintas."""
        assert kalix._aviso_de_cerebro("gemini", "openrouter")
        assert kalix._aviso_de_cerebro("gemini", "ollama")
