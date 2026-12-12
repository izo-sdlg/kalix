"""Pruebas de memoria compartida (chat + agente), seguimiento de tareas y persistencia."""
import json
import sys
import threading
import time
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from kalix_memory import MemoryBank  # noqa: E402
from llm_router import LLMRouter  # noqa: E402


def _router_con_sesion(tmp_path, save_history=True, memory=None):
    router = object.__new__(LLMRouter)
    router.config = SimpleNamespace(
        get=lambda cat, key, default=None: (
            save_history if (cat == "IA" and key == "save_history")
            else (2 if (cat == "IA" and key == "memory_top_k") else default)
        )
    )
    router.memory = memory or SimpleNamespace(recall=Mock(return_value=""))
    router._cli_lock = threading.RLock()
    router._historial_cli = []
    router._historial_openai = []
    router._tareas_agente_recientes = []
    router.ultima_sesion_agy = None
    router.agy_fast_model = "gemini-4-hydrogen-low"
    router._ruta_memoria_sesion = str(tmp_path / "kalix_memoria_sesion.json")
    return router


class TestMemoryBankAgenteYRecientes:
    def test_guardar_tarea_agente_y_recientes(self):
        banco = object.__new__(MemoryBank)
        guardados = {"documents": [], "metadatas": [], "ids": []}

        def fake_add(documents, ids, metadatas):
            guardados["documents"].extend(documents)
            guardados["ids"].extend(ids)
            guardados["metadatas"].extend(metadatas)

        banco.collection = SimpleNamespace(
            add=fake_add,
            count=lambda: len(guardados["documents"]),
            get=lambda include=None: {
                "documents": list(guardados["documents"]),
                "metadatas": list(guardados["metadatas"]),
            },
        )

        ok, _ = banco.guardar_tarea_agente(
            peticion="programa pacman en un html y ábrelo",
            respuesta="Creé pacman.html con tablero y fantasmas.",
            archivos=[r"C:\tmp\pacman.html"],
            cwd=r"C:\tmp",
        )
        assert ok is True
        assert guardados["metadatas"][0]["tipo"] == "conversacion"
        assert guardados["metadatas"][0]["origen"] == "agente"
        assert guardados["metadatas"][0]["cwd"] == r"C:\tmp"
        assert guardados["metadatas"][0]["archivos"] == r"C:\tmp\pacman.html"
        assert "pacman.html" in guardados["documents"][0]

        recientes = banco.recientes(limite=3, origen="agente")
        assert len(recientes) == 1
        assert recientes[0]["cwd"] == r"C:\tmp"
        assert recientes[0]["archivos"] == [r"C:\tmp\pacman.html"]


class TestMemoriaCompartidaRouter:
    def test_chat_y_agente_comparten_historial_y_archivos_creados(self, tmp_path):
        pacman = tmp_path / "pacman.html"
        pacman.write_text("<html>pacman</html>", encoding="utf-8")

        router = _router_con_sesion(tmp_path)
        prompts_enviados = []

        def fake_agy_cli(prompt, **kwargs):
            prompts_enviados.append((kwargs.get("mode"), prompt))
            if kwargs.get("mode") == "auto":
                return "Listo, creé pacman.html."
            return "Hicimos pacman.html hace un momento."

        router.query_agy_cli = fake_agy_cli

        # 1) Turno agente crea pacman.html
        resp_agente = router.ejecutar_tarea_agente(
            prompt=(
                "programa pac man en un html y ábrelo\n\n"
                f"Directorio de trabajo actual: {tmp_path}."
            ),
            cwd=str(tmp_path),
        )
        assert resp_agente == "Listo, creé pacman.html."

        # 2) NeuralThread enriquece el mismo turno con los archivos detectados sin duplicarlo
        router.registrar_tarea_agente(
            peticion="programa pac man en un html y ábrelo",
            respuesta=resp_agente,
            cwd=str(tmp_path),
            archivos=[str(pacman)],
        )
        assert len(router._historial_cli) == 2
        assert str(pacman) in router._historial_cli[1]["content"]

        # 3) El chat rápido ahora SÍ recuerda el Pac-Man y su ruta
        resp_chat = router.query_agy_chat("¿cómo se llama el juego que programaste recién?")
        assert "pacman.html" in resp_chat
        modo_chat, prompt_chat = prompts_enviados[-1]
        assert modo_chat == "plan"
        assert "programa pac man en un html" in prompt_chat
        assert str(pacman) in prompt_chat

        # 4) Una segunda orden al agente recibe historial + trabajo reciente con archivos
        router.ejecutar_tarea_agente(
            prompt=(
                "corrige los fantasmas, solo el rojo se mueve\n\n"
                f"Directorio de trabajo actual: {tmp_path}."
            ),
            cwd=str(tmp_path),
        )
        modo_fix, prompt_fix = prompts_enviados[-1]
        assert modo_fix == "auto"
        assert "programa pac man en un html" in prompt_fix
        assert "TRABAJO RECIENTE CON ARCHIVOS" in prompt_fix
        assert str(pacman) in prompt_fix
        # La consulta semántica a ChromaDB usa la petición limpia, sin el boilerplate técnico
        router.memory.recall.assert_called_with(
            "corrige los fantasmas, solo el rojo se mueve", top_k=2
        )

    def test_memoria_de_sesion_sobrevive_reinicio_y_se_limpia(self, tmp_path):
        pacman = tmp_path / "pacman.html"
        pacman.write_text("<html></html>", encoding="utf-8")

        router1 = _router_con_sesion(tmp_path)
        router1.registrar_tarea_agente(
            peticion="programa pacman en html",
            respuesta="Creé pacman.html.",
            cwd=str(tmp_path),
            archivos=[str(pacman)],
        )
        archivo_sesion = tmp_path / "kalix_memoria_sesion.json"
        assert archivo_sesion.is_file()

        # Simula un reinicio de KALIX con un router nuevo
        router2 = _router_con_sesion(tmp_path)
        router2._cargar_memoria_sesion()
        assert len(router2._historial_cli) == 2
        ctx = router2.ultimo_contexto_agente()
        assert ctx is not None
        assert ctx["cwd"] == str(tmp_path)
        assert ctx["archivos"] == [str(pacman)]

        # Limpiar historial borra memoria corta, contexto de agente y caché en disco
        router2.limpiar_historial_reciente()
        assert router2._historial_cli == []
        assert router2.ultimo_contexto_agente() is None
        assert not archivo_sesion.exists()

    def test_save_history_desactivado_no_guarda_sesion(self, tmp_path):
        router = _router_con_sesion(tmp_path, save_history=False)
        router.registrar_tarea_agente(
            peticion="programa pacman",
            respuesta="Creé pacman.html.",
            cwd=str(tmp_path),
            archivos=[str(tmp_path / "pacman.html")],
        )
        assert router._historial_cli == []
        assert router._tareas_agente_recientes == []
        assert not (tmp_path / "kalix_memoria_sesion.json").exists()


class TestSeguimientoPacManEnNucleo:
    def test_flujo_pacman_y_correccion_sin_repetir_html_o_juego(self, tmp_path, monkeypatch):
        from tests import arnes
        import kalix_neural

        escritorio_fake = tmp_path / "Desktop"
        escritorio_fake.mkdir()

        router = _router_con_sesion(tmp_path)
        router.proveedor_disponible = lambda p: p == "agy_cli"
        llamadas_agente = []

        def fake_agy_cli(prompt, cwd=None, mode="auto", **kwargs):
            llamadas_agente.append({"prompt": prompt, "cwd": cwd, "mode": mode})
            if len(llamadas_agente) == 1:
                (escritorio_fake / "pacman.html").write_text(
                    "<html>v1 solo rojo</html>", encoding="utf-8"
                )
                return "Listo, creé pacman.html en tu escritorio."
            (escritorio_fake / "pacman.html").write_text(
                "<html>v2 todos los fantasmas se mueven</html>", encoding="utf-8"
            )
            return "Corregido: ahora los cuatro fantasmas se mueven en pacman.html."

        router.query_agy_cli = fake_agy_cli
        router.cli_runner = SimpleNamespace(workspace_agy=lambda: str(tmp_path / "ws"))
        router.memory = SimpleNamespace(
            recall=Mock(return_value=""),
            guardar_tarea_agente=Mock(return_value=(True, "ok")),
            guardar_conversacion=Mock(return_value=(True, "ok")),
            limpiar_conversaciones=Mock(return_value=(True, "Historial borrado.")),
        )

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
        n.brain = router
        n._responder = Mock()
        n.terminal_signal = Mock()
        n.widget_signal = Mock()
        n.ia_estado_signal = Mock()
        n._ruta_escritorio_real = lambda: str(escritorio_fake)

        # Ejecuta el archivado síncrono para poder verificarlo sin carreras
        hilos = []

        class HiloSincrono:
            def __init__(self, target, args=(), daemon=True):
                self._target = target
                self._args = args

            def start(self):
                hilos.append((self._target, self._args))
                self._target(*self._args)

        monkeypatch.setattr(kalix_neural.threading, "Thread", HiloSincrono)
        abiertos = []
        monkeypatch.setattr(
            kalix_neural.os, "startfile", lambda ruta: abiertos.append(ruta), raising=False
        )

        # 1) Pide programar Pac-Man en su escritorio y abrirlo
        assert n._chat_con_ia("programa pac man en un html en mi escritorio y ábrelo") is True
        assert abiertos == [str(escritorio_fake / "pacman.html")]
        assert router.memory.guardar_tarea_agente.call_count == 1
        assert len(router._historial_cli) == 2

        # 2) Pide corregir los fantasmas SIN decir "html", "archivo", "juego" ni "escritorio"
        assert n._chat_con_ia("corrige los fantasmas, solo el rojo se mueve") is True
        assert len(llamadas_agente) == 2
        # Heredó automáticamente la carpeta del Escritorio y recibió la referencia a pacman.html
        assert llamadas_agente[1]["cwd"] == str(escritorio_fake)
        assert "pacman.html" in llamadas_agente[1]["prompt"]
        assert "CONTINUACIÓN DE TAREA RECIENTE" in llamadas_agente[1]["prompt"]
        assert router.memory.guardar_tarea_agente.call_count == 2

        # 3) Preguntas informativas o cortesía NO disparan el agente innecesariamente
        assert n._es_continuacion_agente("gracias") is False
        assert n._es_continuacion_agente("quién inventó pacman") is False
        assert n._es_continuacion_agente("qué archivo creaste recién") is False
        assert n._es_continuacion_agente("los fantasmas no se mueven") is True

        # 4) "ábrelo de nuevo" reabre pacman.html directo sin volver a llamar a la IA
        assert n._chat_con_ia("ábrelo de nuevo") is True
        assert abiertos[-1] == str(escritorio_fake / "pacman.html")
        assert len(llamadas_agente) == 2

        # 5) Limpiar el historial limpia memoria a largo plazo y también la memoria corta
        msg = n._limpiar_historial_completo()
        assert msg == "Historial borrado."
        assert router._historial_cli == []
        assert router.ultimo_contexto_agente() is None
        assert n._es_continuacion_agente("corrige los fantasmas") is False

    def test_te_acuerdas_usa_proveedor_configurado_en_vez_de_forzar_ollama(self):
        from tests import arnes

        n = arnes.nuevo_despachador()
        n._turno = 1
        n._pensando_turno = None
        n.config = SimpleNamespace(
            get=lambda cat, key, default=None: (
                "agy_cli" if (cat == "IA" and key == "provider") else default
            )
        )
        n.brain = Mock()
        n.brain.proveedor_disponible.return_value = True
        n.brain.generate.return_value = "Sí, hace un momento programamos pacman.html."
        n._responder = Mock()
        n.terminal_signal = Mock()
        n.ia_estado_signal = Mock()

        n._h_te_acuerdas("te acuerdas del pacman que hiciste", "te acuerdas del pacman que hiciste")
        n.brain.generate.assert_called_once_with(
            prompt="te acuerdas del pacman que hiciste",
            provider="agy_cli",
            con_respaldo=False,
        )
        n._responder.assert_called_once_with(
            "[KALIX]: Sí, hace un momento programamos pacman.html."
        )
