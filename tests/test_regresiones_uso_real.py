"""Pruebas de regresión para flujos reales: Word/agente, memoria local, Spotify y voz."""
import os
import sys
import threading
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from file_controller import FileController  # noqa: E402
from llm_router import LLMRouter  # noqa: E402
from tests import arnes  # noqa: E402


def _router_ligero(tmp_path):
    router = object.__new__(LLMRouter)
    router.config = SimpleNamespace(
        get=lambda cat, key, default=None: (
            True if (cat == "IA" and key == "save_history")
            else (2 if (cat == "IA" and key == "memory_top_k") else default)
        )
    )
    router.memory = SimpleNamespace(
        recall=Mock(return_value=""),
        guardar_tarea_agente=Mock(return_value=(True, "ok")),
        guardar_conversacion=Mock(return_value=(True, "ok")),
        limpiar_conversaciones=Mock(return_value=(True, "Historial borrado.")),
    )
    router._cli_lock = threading.RLock()
    router._historial_cli = []
    router._historial_openai = []
    router._tareas_agente_recientes = []
    router._contexto_local = {}
    router.ultima_sesion_agy = None
    router.agy_fast_model = "gemini-4-hydrogen-low"
    router._ruta_memoria_sesion = str(tmp_path / "kalix_memoria_sesion.json")
    router.proveedor_disponible = lambda p: p == "agy_cli"
    router.cli_runner = SimpleNamespace(workspace_agy=lambda: str(tmp_path / "ws"))
    return router


def _nucleo_prueba(tmp_path, router=None):
    n = arnes.nuevo_despachador()
    n.running = True
    n._turno = 1
    n._pensando_turno = None
    n.config = SimpleNamespace(
        get=lambda cat, key, default=None: (
            "agy_cli" if (cat == "IA" and key == "provider")
            else (True if (cat == "IA" and key == "save_history") else default)
        )
    )
    n.brain = router or _router_ligero(tmp_path)
    n.terminal_signal = Mock()
    n.widget_signal = Mock()
    n.ia_estado_signal = Mock()
    n.voice = SimpleNamespace(speak_blocking=Mock())
    n.manos = Mock()
    n.manos.reproducir_en_youtube.side_effect = lambda q: f"Reproduciendo {q} en YouTube."
    n.manos.reproducir_en_spotify.side_effect = lambda q: f"Reproduciendo '{q}' en Spotify."
    n.manos.obtener_hora_fecha.return_value = "Son las 11:45 PM."
    return n


@pytest.mark.parametrize("frase", [
    "crea un archivo word largo en el que se indique un resumen no muy corto acerca de la mision apolo",
    "crea un archivo con un resumen sobre la mision apolo",
    "crea un archivo pdf con las conclusiones del experimento",
    "crea un archivo html con un juego de snake",
])
def test_crea_archivo_word_o_generativo_va_al_agente_no_a_txt_vacio(tmp_path, frase):
    router = _router_ligero(tmp_path)
    llamadas = []
    router.query_agy_cli = lambda prompt, **kw: (
        llamadas.append((prompt, kw)) or "Listo, creé el documento solicitado."
    )
    n = _nucleo_prueba(tmp_path, router)
    n.file_controller = Mock()

    assert n.procesar_comando(frase) is True
    n.file_controller.crear_archivo.assert_not_called()
    assert len(llamadas) == 1
    assert llamadas[0][1].get("mode") == "auto"


def test_crea_nota_simple_local_se_registra_y_abrelo_la_abre(tmp_path, monkeypatch):
    import kalix_neural

    n = _nucleo_prueba(tmp_path)
    fc = FileController()
    fc._resolver_carpeta = lambda carpeta="documentos": str(tmp_path)
    n.file_controller = fc

    abiertos = []
    monkeypatch.setattr(
        kalix_neural.os, "startfile", lambda ruta: abiertos.append(ruta), raising=False
    )

    assert n.procesar_comando("crea un archivo llamado compras con el contenido leche y pan") is True
    archivo = tmp_path / "compras.txt"
    assert archivo.is_file()
    assert archivo.read_text(encoding="utf-8") == "leche y pan"
    assert len(n.brain._historial_cli) == 2
    assert n.brain._historial_cli[0]["origen"] == "local"

    # Inmediatamente después, "ábrelo" debe abrir el archivo recién creado sin pedir aclaración a la IA
    n.brain.generate = Mock(side_effect=AssertionError("No debió llamar a la IA"))
    assert n.procesar_comando("ábrelo") is True
    assert abiertos == [str(archivo.resolve())]


def test_reproduce_youtube_queda_en_memoria_y_ahora_en_spotify_cambia_directo(tmp_path):
    router = _router_ligero(tmp_path)
    n = _nucleo_prueba(tmp_path, router)

    assert n.procesar_comando("reproduce la romana") is True
    n.manos.reproducir_en_youtube.assert_called_once_with("la romana")

    bloque = router._bloque_historial_reciente()
    assert "reproduce la romana" in bloque
    assert "Reproduciendo la romana en YouTube." in bloque

    # "ahora en spotify" reutiliza "la romana" directamente sin perder contexto
    router.generate = Mock(side_effect=AssertionError("No debió consultar IA para cambiar a Spotify"))
    assert n.procesar_comando("ahora en spotify") is True
    n.manos.reproducir_en_spotify.assert_called_once_with("la romana")
    assert any(
        "Reproduciendo 'la romana' en Spotify." in item["content"]
        for item in router._historial_cli
    )


def test_accion_local_reloj_queda_en_historial_y_borrado_no_contamina(tmp_path):
    router = _router_ligero(tmp_path)
    n = _nucleo_prueba(tmp_path, router)

    assert n.procesar_comando("qué hora es") is True
    assert len(router._historial_cli) == 2
    assert router._historial_cli[0] == {
        "role": "user",
        "content": "qué hora es",
        "origen": "local",
    }
    assert "11:45 PM" in router._historial_cli[1]["content"]

    # Pedir borrar historial no añade un turno local que vuelva a ensuciarlo
    n._pedir_confirmacion = Mock()
    n.procesar_comando("borra el historial de conversaciones")
    assert len(router._historial_cli) == 2


def test_limpiar_para_voz_quita_enlaces_markdown_de_agy():
    from voice_engine import limpiar_para_voz

    crudo = "Se ha creado el archivo [snake.html](file:///C:/Users/demo/Desktop/snake.html) listo."
    assert limpiar_para_voz(crudo) == "Se ha creado el archivo snake.html listo."

