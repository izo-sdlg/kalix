"""
Tests de la cadena de respaldo del router LLM (Paso 4).

Lo que se prueba no es que hable con Gemini, sino que REACCIONE distinto
según por qué falló. Antes los tres motivos -sin clave, sin red, cuota
agotada- llegaban como texto que empezaba por "[Error" y se trataban
igual: probar con el siguiente a ver si suena la flauta.
"""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from llm_router import (  # noqa: E402
    ErrorProveedor, LimiteExcedido, LLMRouter, SinConexion, SinCredenciales)


class RouterFalso(LLMRouter):
    """
    Un router que no habla con nadie.

    Se salta __init__ para no cargar ChromaDB ni el SDK de Google: aquí
    solo interesa la lógica de decisión, que es pura.
    """

    def __init__(self, respuestas, disponibles=("gemini", "openrouter", "ollama")):
        self.respuestas = respuestas      # proveedor -> texto o excepción
        self.disponibles = set(disponibles)
        self.llamados = []                # a quién se llamó, en orden
        self.default_provider = "gemini"

    def proveedor_disponible(self, provider):
        return provider in self.disponibles

    def _despachar(self, provider, prompt, model):
        self.llamados.append(provider)
        resultado = self.respuestas.get(provider, ErrorProveedor("sin definir", provider))
        if isinstance(resultado, Exception):
            raise resultado
        return resultado


@pytest.fixture(autouse=True)
def sin_esperas(monkeypatch):
    """Que los reintentos no hagan esperar de verdad a la suite."""
    import llm_router
    monkeypatch.setattr(llm_router.time, "sleep", lambda s: None)


class TestCaminoFeliz:
    def test_devuelve_lo_que_responde_el_proveedor(self):
        router = RouterFalso({"gemini": "hola"})
        assert router.generate("qué tal", provider="gemini") == "hola"

    def test_sin_respaldo_no_prueba_con_nadie_más(self):
        router = RouterFalso({"gemini": SinCredenciales("sin clave", "gemini")})
        with pytest.raises(SinCredenciales):
            router.generate("hola", provider="gemini", con_respaldo=False)
        assert router.llamados == ["gemini"]


class TestSinCredenciales:
    def test_pasa_al_siguiente(self):
        router = RouterFalso({
            "gemini": SinCredenciales("sin clave", "gemini"),
            "openrouter": "respondo yo",
        })
        assert router.generate("hola", provider="gemini") == "respondo yo"
        assert router.llamados == ["gemini", "openrouter"]


class TestSinConexion:
    def test_un_fallo_de_red_en_la_nube_se_salta_el_resto_de_la_nube(self):
        """
        El cambio que más se nota: sin internet, esperar el timeout de
        OpenRouter para que diga lo mismo que Gemini es tiempo tirado con
        el usuario delante esperando una respuesta hablada.
        """
        router = RouterFalso({
            "gemini": SinConexion("no hay red", "gemini"),
            "openrouter": "no debería llegar aquí",
            "ollama": "respondo yo, que soy local",
        })

        assert router.generate("hola", provider="gemini") == "respondo yo, que soy local"
        assert router.llamados == ["gemini", "ollama"]
        assert "openrouter" not in router.llamados

    def test_que_falle_el_local_no_descarta_la_nube(self):
        """Ollama caído es "no está levantado", no "no hay internet"."""
        router = RouterFalso({
            "ollama": SinConexion("no está levantado", "ollama"),
            "gemini": "respondo yo",
        })
        assert router.generate("hola", provider="ollama") == "respondo yo"
        assert "gemini" in router.llamados


class TestLimiteExcedido:
    def test_prueba_antes_con_otro_proveedor_que_esperar(self):
        """
        Con alternativa disponible, cambiar de proveedor es instantáneo y
        dormir no. La espera es el último recurso, no el primero.
        """
        router = RouterFalso({
            "gemini": LimiteExcedido("cuota agotada", "gemini"),
            "openrouter": "respondo yo",
        })
        assert router.generate("hola", provider="gemini") == "respondo yo"

    def test_sin_alternativa_espera_y_reintenta_una_vez(self):
        intentos = {"n": 0}

        class RouterQueSeRecupera(RouterFalso):
            def _despachar(self, provider, prompt, model):
                self.llamados.append(provider)
                intentos["n"] += 1
                if intentos["n"] == 1:
                    raise LimiteExcedido("cuota agotada", "gemini")
                return "a la segunda sí"

        router = RouterQueSeRecupera({}, disponibles=("gemini",))
        assert router.generate("hola", provider="gemini") == "a la segunda sí"
        assert router.llamados == ["gemini", "gemini"]

    def test_si_el_reintento_tampoco_va_lanza_el_error(self):
        router = RouterFalso(
            {"gemini": LimiteExcedido("cuota agotada", "gemini")},
            disponibles=("gemini",))
        with pytest.raises(LimiteExcedido):
            router.generate("hola", provider="gemini")


class TestCuandoNadieResponde:
    def test_lanza_el_ultimo_error_con_su_tipo(self):
        router = RouterFalso({
            "gemini": SinCredenciales("sin clave", "gemini"),
            "openrouter": SinCredenciales("sin clave", "openrouter"),
            "ollama": SinConexion("no levantado", "ollama"),
        })
        with pytest.raises(SinConexion):
            router.generate("hola", provider="gemini")

    def test_sin_ningun_proveedor_disponible_dice_cuales_miro(self):
        """
        Sin esta lista el usuario no sabe si el problema es su clave, el
        proveedor que eligió o que Ollama no está levantado.
        """
        router = RouterFalso({}, disponibles=())

        with pytest.raises(SinCredenciales) as fallo:
            router.generate("hola", provider="gemini")

        mensaje = str(fallo.value)
        assert "gemini" in mensaje and "openrouter" in mensaje and "ollama" in mensaje
        assert router.llamados == []  # ni una sola llamada de red


class TestClasificacionDeFallos:
    """
    Los SDK no comparten jerarquía de excepciones, así que el tipo se
    deduce del texto. Es la parte más frágil del cambio y por eso está
    aislada en una función y cubierta aquí.
    """

    @pytest.mark.parametrize("mensaje,esperado", [
        ("429 Too Many Requests", LimiteExcedido),
        ("RESOURCE_EXHAUSTED: quota exceeded", LimiteExcedido),
        ("API key not valid", SinCredenciales),
        ("401 Unauthorized", SinCredenciales),
        ("Connection timed out", SinConexion),
        ("getaddrinfo failed", SinConexion),
        ("El modelo devolvió algo raro", ErrorProveedor),
    ])
    def test_traduce_el_texto_al_tipo(self, mensaje, esperado):
        fallo = LLMRouter._clasificar_fallo(Exception(mensaje), "gemini")
        assert isinstance(fallo, esperado)
        assert fallo.proveedor == "gemini"

    def test_el_limite_gana_a_la_credencial_si_aparecen_los_dos(self):
        """"429: your API key exceeded its quota" es cuota, no clave inválida."""
        fallo = LLMRouter._clasificar_fallo(
            Exception("429: your api key exceeded its quota"), "gemini")
        assert isinstance(fallo, LimiteExcedido)
