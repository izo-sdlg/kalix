"""Tests del enrutador LLM actual: Antigravity CLI (`agy_cli`) + Ollama local (`ollama`)."""
import os
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from llm_router import (  # noqa: E402
    CanceladoPorUsuario,
    ErrorProveedor,
    LimiteExcedido,
    LLMRouter,
    SinConexion,
    SinCredenciales,
)


class RouterFalso(LLMRouter):
    """Router sin ChromaDB ni subprocesos reales para probar la lógica pura de enrutamiento."""

    def __init__(self, respuestas, disponibles=("agy_cli", "ollama")):
        self.respuestas = respuestas
        self.disponibles = set(disponibles)
        self.llamados = []
        self.default_provider = "agy_cli"
        self.ultimo_proveedor = None
        self.ultimo_error_respaldo = ""
        self._limitados_hasta = {}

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
    import llm_router
    monkeypatch.setattr(llm_router.time, "sleep", lambda s: None)


class TestCaminoFeliz:
    def test_devuelve_lo_que_responde_el_proveedor(self):
        router = RouterFalso({"agy_cli": "hola"})
        assert router.generate("qué tal", provider="agy_cli") == "hola"
        assert router.ultimo_proveedor == "agy_cli"

    def test_sin_respaldo_no_prueba_con_ollama(self):
        router = RouterFalso({
            "agy_cli": SinCredenciales("sin sesión", "agy_cli"),
            "ollama": "no debe correr",
        })
        with pytest.raises(SinCredenciales):
            router.generate("hola", provider="agy_cli", con_respaldo=False)
        assert router.llamados == ["agy_cli"]

    @pytest.mark.parametrize("legado", ["gemini_cli", "openai", "gemini"])
    def test_proveedores_retirados_son_rechazados(self, legado):
        router = RouterFalso({"agy_cli": "hola", "ollama": "local"})
        with pytest.raises(ErrorProveedor):
            router.generate("hola", provider=legado)


class TestRespaldoYLocal:
    def test_agy_sin_credenciales_o_red_cae_a_ollama_con_respaldo(self):
        router = RouterFalso({
            "agy_cli": SinConexion("sin red", "agy_cli"),
            "ollama": "respondo yo, que soy local",
        })
        assert router.generate("hola", provider="agy_cli", con_respaldo=True) == "respondo yo, que soy local"
        assert router.llamados == ["agy_cli", "ollama"]
        assert router.ultimo_proveedor == "ollama"

    def test_ollama_caido_cae_a_agy_si_hay_respaldo(self):
        router = RouterFalso({
            "ollama": SinConexion("no está levantado", "ollama"),
            "agy_cli": "respondo desde agy",
        })
        assert router.generate("hola", provider="ollama", con_respaldo=True) == "respondo desde agy"
        assert router.llamados == ["ollama", "agy_cli"]

    def test_sin_ningun_proveedor_disponible_informa_cuales_miro(self):
        router = RouterFalso({}, disponibles=())
        with pytest.raises(SinCredenciales) as fallo:
            router.generate("hola", provider="agy_cli")
        mensaje = str(fallo.value)
        assert "agy_cli" in mensaje and "ollama" in mensaje
        assert router.llamados == []


class TestRescateYCuarentena:
    def test_reintenta_agy_limitado_antes_de_caer_a_ollama(self):
        intentos = {"n": 0}

        class RouterCongestionado(RouterFalso):
            def _despachar(self, provider, prompt, model):
                self.llamados.append(provider)
                if provider == "agy_cli":
                    intentos["n"] += 1
                    if intentos["n"] == 1:
                        raise LimiteExcedido("cuota temporal", "agy_cli")
                    return "agy recuperado"
                return "ollama"

        router = RouterCongestionado({})
        assert router.generate("hola") == "agy recuperado"
        assert router.ultimo_proveedor == "agy_cli"
        assert router.llamados == ["agy_cli", "agy_cli"]
        assert router._limitados_hasta == {}

    def test_cuarentena_evita_esperar_dos_veces_y_cae_a_ollama(self):
        router = RouterFalso({
            "agy_cli": LimiteExcedido("cuota diaria", "agy_cli"),
            "ollama": "phi3 al rescate",
        })
        assert router.generate("primera") == "phi3 al rescate"
        assert router.llamados == ["agy_cli", "agy_cli", "ollama"]

        router.llamados.clear()
        assert router.generate("segunda") == "phi3 al rescate"
        assert router.llamados == ["agy_cli", "ollama"]

    def test_cancelado_por_usuario_nunca_dispara_respaldo_ni_cuarentena(self):
        router = RouterFalso({
            "agy_cli": CanceladoPorUsuario("cancelado", "agy_cli"),
            "ollama": "no debe correr",
        })
        with pytest.raises(CanceladoPorUsuario):
            router.generate("hola", provider="agy_cli")
        assert router.llamados == ["agy_cli"]

    def test_reintentar_limitados_propaga_cancelacion(self):
        intentos = {"n": 0}

        class RouterCanceladoEnReintento(RouterFalso):
            def _despachar(self, provider, prompt, model):
                self.llamados.append(provider)
                if provider == "agy_cli":
                    intentos["n"] += 1
                    if intentos["n"] == 1:
                        raise LimiteExcedido("429", "agy_cli")
                    raise CanceladoPorUsuario("cancelado", "agy_cli")
                return "ollama no debe correr"

        router = RouterCanceladoEnReintento({})
        with pytest.raises(CanceladoPorUsuario):
            router.generate("hola", provider="agy_cli")
        assert "ollama" not in router.llamados
        assert router._limitados_hasta == {}


class TestAgyChatVisionYMemoria:
    def test_memory_top_k_cero_desactiva_recall(self):
        router = object.__new__(LLMRouter)
        router.config = SimpleNamespace(get=lambda c, k, d=None: 0 if k == "memory_top_k" else d)
        router.memory = SimpleNamespace(recall=Mock(return_value="recuerdo"))
        assert router._cuantos_recuerdos() == 0
        assert router._enriquecer_con_memoria("hola") == "hola"
        router.memory.recall.assert_not_called()

    def test_chat_rapido_agy_usa_mode_plan_effort_low_y_limpia_prefijo_kalix(self, tmp_path):
        router = object.__new__(LLMRouter)
        router.config = SimpleNamespace(get=lambda c, k, d=None: True if k == "save_history" else d)
        router.memory = SimpleNamespace(recall=Mock(return_value=""))
        router._cli_lock = None
        router._historial_cli = []
        router._tareas_agente_recientes = []
        router.agy_fast_model = "gemini-4-hydrogen-low"
        router._ruta_memoria_sesion = str(tmp_path / "sesion.json")
        router.query_agy_cli = Mock(return_value="KALIX: Nikola Tesla fue un inventor.")

        res = router.query_agy_chat("¿Quién fue Nikola Tesla?")
        assert res == "Nikola Tesla fue un inventor."
        _, kwargs = router.query_agy_cli.call_args
        assert kwargs["mode"] == "plan"
        assert kwargs["effort"] == "low"
        assert kwargs["model"] == "gemini-4-hydrogen-low"
        assert router._historial_cli[-1]["content"] == "Nikola Tesla fue un inventor."

    def test_vision_usa_antigravity_rapido(self):
        router = object.__new__(LLMRouter)
        router.default_provider = "agy_cli"
        router.agy_fast_model = "gemini-4-hydrogen-low"
        router.query_agy_cli = Mock(return_value="KALIX: Veo tu escritorio.")

        assert router.query_vision("qué hay", "captura.png") == "Veo tu escritorio."
        _, kwargs = router.query_agy_cli.call_args
        assert kwargs["mode"] == "plan"
        assert kwargs["effort"] == "low"
        assert kwargs["model"] == "gemini-4-hydrogen-low"
        assert "captura.png" in kwargs["prompt"]

    def test_ejecutar_tarea_agente_quita_prefijo_kalix_y_usa_modo_auto(self):
        router = object.__new__(LLMRouter)
        router.query_agy_cli = Mock(return_value="KALIX: Listo, creé el documento.")
        cb = lambda t, e: None

        res = router.ejecutar_tarea_agente("haz un word", cwd="C:/tmp", on_progreso=cb)
        assert res == "Listo, creé el documento."
        _, kwargs = router.query_agy_cli.call_args
        assert kwargs["mode"] == "auto"
        assert kwargs["cwd"] == "C:/tmp"

    def test_guardar_memoria_sesion_limpia_tmp_si_falla_replace(self, tmp_path, monkeypatch):
        ruta = tmp_path / "kalix_memoria_sesion.json"
        ruta.write_text('{"historial_cli": []}', encoding="utf-8")
        router = object.__new__(LLMRouter)
        router.config = SimpleNamespace(get=lambda c, k, d=None: True if k == "save_history" else d)
        router._historial_cli = [{"role": "user", "content": "hola", "origen": "chat"}]
        router._tareas_agente_recientes = []
        router._ruta_memoria_sesion = str(ruta)

        monkeypatch.setattr(os, "replace", lambda src, dst: (_ for _ in ()).throw(OSError("disco lleno")))
        router._guardar_memoria_sesion()
        assert ruta.read_text(encoding="utf-8") == '{"historial_cli": []}'
        assert not list(tmp_path.glob("*.tmp"))
