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

    def __init__(self, respuestas, disponibles=("gemini", "openai", "ollama")):
        self.respuestas = respuestas      # proveedor -> texto o excepción
        self.disponibles = set(disponibles)
        self.llamados = []                # a quién se llamó, en orden
        self.default_provider = "gemini"
        self.ultimo_proveedor = None
        self._limitados_hasta = {}        # cuarentena tras un límite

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
            "openai": "respondo yo",
        })
        assert router.generate("hola", provider="gemini") == "respondo yo"
        assert router.llamados == ["gemini", "openai"]


class TestSinConexion:
    def test_un_fallo_de_endpoint_prueba_otro_proveedor_de_nube(self):
        """
        La caída de Gemini no demuestra que OpenAI esté inaccesible.
        """
        router = RouterFalso({
            "gemini": SinConexion("no hay red", "gemini"),
            "openai": "respondo yo desde otra nube",
            "ollama": "respondo yo, que soy local",
        })

        assert router.generate("hola", provider="gemini") == "respondo yo desde otra nube"
        assert router.llamados == ["gemini", "openai"]
        assert "ollama" not in router.llamados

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
            "openai": "respondo yo",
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
            "openai": SinCredenciales("sin clave", "openai"),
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
        assert "gemini" in mensaje and "openai" in mensaje and "ollama" in mensaje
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


class TestRescateAntesDeBajarALocal:
    """
    El salto de nube a local es el más caro de la cadena: se pasa de un
    modelo de decenas de miles de millones de parámetros a uno de tres,
    que obedece la personalidad a medias y se nota en cada frase.

    Y muchos límites son de segundos: los modelos gratuitos de OpenAI
    comparten pozo entre todos sus usuarios y contestan "temporarily
    rate-limited upstream, retry shortly". Antes, con Ollama levantado
    -que lo está siempre-, ese 429 pasajero mandaba la pregunta a phi3 sin
    esperar los cinco segundos que la habrían salvado.
    """

    def test_espera_y_reintenta_la_nube_antes_de_caer_a_lo_local(self):
        intentos = {"n": 0}

        class RouterCongestionado(RouterFalso):
            def _despachar(self, provider, prompt, model):
                self.llamados.append(provider)
                if provider == "openai":
                    intentos["n"] += 1
                    if intentos["n"] == 1:
                        raise LimiteExcedido("pozo compartido", "openai")
                    return "el modelo grande, a la segunda"
                if provider == "gemini":
                    raise LimiteExcedido("cuota diaria", "gemini")
                return "phi3 respondiendo peor"

        router = RouterCongestionado({})
        assert router.generate("hola") == "el modelo grande, a la segunda"
        assert router.ultimo_proveedor == "openai"
        assert "ollama" not in router.llamados

    def test_si_la_nube_sigue_caida_se_responde_igual_desde_local(self):
        """Callar no es una opción: se intenta el rescate y, si no, phi3."""
        router = RouterFalso({
            "gemini": LimiteExcedido("cuota diaria", "gemini"),
            "openai": LimiteExcedido("pozo compartido", "openai"),
            "ollama": "phi3 al rescate",
        })
        assert router.generate("hola") == "phi3 al rescate"
        assert router.ultimo_proveedor == "ollama"

    def test_con_otra_nube_disponible_no_espera(self):
        """
        La espera es solo para no caer a local. Si queda otra nube, cambiar
        de proveedor es instantáneo y dormir no.
        """
        router = RouterFalso({
            "gemini": LimiteExcedido("cuota", "gemini"),
            "openai": "respondo yo, sin esperas",
        })
        assert router.generate("hola") == "respondo yo, sin esperas"
        assert router.llamados == ["gemini", "openai"]

    def test_un_fallo_que_no_es_limite_no_merece_espera(self):
        """Sin clave o caído, reintentar da exactamente lo mismo."""
        router = RouterFalso({
            "gemini": SinCredenciales("sin clave", "gemini"),
            "openai": ErrorProveedor("respuesta rara", "openai"),
            "ollama": "phi3",
        })
        assert router.generate("hola") == "phi3"
        assert router.llamados == ["gemini", "openai", "ollama"]


class TestCuarentenaTrasUnLimite:
    """
    Los dos límites que existen se ven igual desde fuera y piden lo
    contrario: la congestión pasajera se cura esperando, la cuota diaria
    agotada no se cura nunca. Averiguar cuál es cuesta un intento; la
    cuarentena hace que se pague una vez y no en cada pregunta del día.
    """

    def _router_sin_nube(self):
        return RouterFalso({
            "gemini": LimiteExcedido("cuota diaria agotada", "gemini"),
            "ollama": "phi3",
        }, disponibles=("gemini", "ollama"))

    def test_el_primer_fallo_se_paga_una_vez(self):
        router = self._router_sin_nube()
        router.generate("hola")
        # gemini, el reintento de gemini, y luego ollama
        assert router.llamados == ["gemini", "gemini", "ollama"]

    def test_la_segunda_pregunta_ya_no_espera(self):
        """
        Sin esto, con la cuota diaria agotada KALIX se quedaría callado
        unos segundos antes de CADA respuesta durante el resto del día.
        """
        router = self._router_sin_nube()
        router.generate("primera")
        router.llamados.clear()

        router.generate("segunda")
        assert router.llamados == ["gemini", "ollama"]  # sin reintento

    def test_un_reintento_que_funciona_levanta_la_cuarentena(self):
        intentos = {"n": 0}

        class RouterQueSeRecupera(RouterFalso):
            def _despachar(self, provider, prompt, model):
                self.llamados.append(provider)
                if provider != "gemini":
                    return "phi3"
                intentos["n"] += 1
                if intentos["n"] == 1:
                    raise LimiteExcedido("congestión", "gemini")
                return "gemini recuperado"

        router = RouterQueSeRecupera({}, disponibles=("gemini", "ollama"))
        assert router.generate("hola") == "gemini recuperado"
        assert router._limitados_hasta == {}


class TestProveedoresCLI:
    def test_cadena_cli_nunca_escala_a_openai_de_pago(self):
        router = RouterFalso(
            {
                "gemini_cli": SinConexion("sin red", "gemini_cli"),
                "agy_cli": SinConexion("sin red", "agy_cli"),
                "openai": "NO DEBE LLAMARSE",
                "ollama": "local al rescate",
            },
            disponibles=("gemini_cli", "agy_cli", "openai", "ollama"),
        )
        assert router.generate("hola", provider="gemini_cli") == "local al rescate"
        assert router.llamados == ["gemini_cli", "agy_cli", "ollama"]
        assert "openai" not in router.llamados

    def test_cancelado_por_usuario_no_dispara_respaldo(self):
        from llm_router import CanceladoPorUsuario

        router = RouterFalso(
            {
                "gemini_cli": CanceladoPorUsuario("cancelado", "gemini_cli"),
                "agy_cli": "no debe correr",
                "ollama": "no debe correr",
            },
            disponibles=("gemini_cli", "agy_cli", "ollama"),
        )
        with pytest.raises(CanceladoPorUsuario):
            router.generate("hola", provider="gemini_cli")
        assert router.llamados == ["gemini_cli"]

    def test_memory_top_k_cero_desactiva_recall(self):
        from types import SimpleNamespace
        from unittest.mock import Mock

        router = object.__new__(LLMRouter)
        router.config = SimpleNamespace(get=lambda c, k, d=None: 0 if k == "memory_top_k" else d)
        router.memory = SimpleNamespace(recall=Mock(return_value="recuerdo"))
        assert router._cuantos_recuerdos() == 0
        assert router._enriquecer_con_memoria("hola") == "hola"
        router.memory.recall.assert_not_called()

    def test_vision_cli_usa_gemini_cli_sin_tocar_openai(self):
        from unittest.mock import Mock

        router = object.__new__(LLMRouter)
        router.default_provider = "gemini_cli"
        router.query_gemini_cli = Mock(return_value="KALIX: Veo tu escritorio.")
        router.query_openai = Mock(side_effect=AssertionError("No debe usar OpenAI"))

        assert router.query_vision("qué hay", "captura.png") == "Veo tu escritorio."
        router.query_gemini_cli.assert_called_once_with("qué hay", image_path="captura.png")

    def test_ejecutar_tarea_agente_quita_prefijo_kalix(self):
        from unittest.mock import Mock

        router = object.__new__(LLMRouter)
        router.query_agy_cli = Mock(return_value="KALIX: Listo, creé el documento.")
        cb = lambda t, e: None

        res = router.ejecutar_tarea_agente("haz un word", cwd="C:/tmp", on_progreso=cb)
        assert res == "Listo, creé el documento."
        router.query_agy_cli.assert_called_once()

