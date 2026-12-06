"""Pruebas unitarias para cli_brain.py (sin invocar red ni gastar cuota)."""
import io
import json
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import cli_brain  # noqa: E402
from cli_brain import (  # noqa: E402
    CLIBrainRunner,
    CLICancelado,
    CLILimiteExcedido,
    CLISinBinario,
    CLISinConexion,
    CLISinCredenciales,
    CLITimeout,
    ErrorCLI,
)


class FakePopen:
    """Simula subprocess.Popen para probar gemini_cli y agy_cli sin procesos reales."""

    def __init__(self, stdout="", stderr="", returncode=0, delay=0.0,
                 timeout_on_communicate=False, stream_lines=None):
        self._stdout_text = stdout
        self._stderr_text = stderr
        self.returncode = returncode
        self._delay = delay
        self._timeout_on_communicate = timeout_on_communicate
        self._stream_lines = stream_lines
        self.pid = 99999
        self.terminated = False
        self.killed = False
        self.stdin_received = None
        self._done = threading.Event()

        if stream_lines is not None:
            self.stdout = self._iter_stream()
        else:
            self.stdout = io.StringIO(stdout)
        self.stderr = io.StringIO(stderr)

    def _iter_stream(self):
        for line in self._stream_lines:
            if self._delay:
                time.sleep(self._delay)
            if self.terminated or self.killed:
                break
            yield line

    def communicate(self, input=None, timeout=None):
        self.stdin_received = input
        if self._delay:
            self._done.wait(self._delay)
        if self._timeout_on_communicate and not self.terminated:
            raise subprocess.TimeoutExpired(cmd="fake", timeout=timeout or 1)
        return self._stdout_text, self._stderr_text

    def poll(self):
        return self.returncode if (self.terminated or self.killed or self._done.is_set()) else None

    def wait(self, timeout=None):
        self._done.set()
        return self.returncode

    def terminate(self):
        self.terminated = True
        self._done.set()

    def kill(self):
        self.killed = True
        self._done.set()


class TestGeminiCLI:
    def test_extrae_json_aunque_haya_advertencias_previas(self):
        llamadas = []
        salida = (
            "Warning: Basic terminal detected\n"
            "Ripgrep is not available.\n"
            + json.dumps({
                "session_id": "sess-123",
                "response": "Nikola Tesla fue un inventor e ingeniero.",
                "stats": {"models": {"gemini-3.8-flash": {}}},
            })
        )
        fake = FakePopen(stdout=salida, returncode=0)

        def factory(args, **kwargs):
            llamadas.append((args, kwargs))
            return fake

        runner = CLIBrainRunner(gemini_cmd=["node", "gemini.js"], popen_factory=factory)
        res = runner.consultar_gemini(
            "¿Quién fue Nikola Tesla?",
            system_prompt="Responde breve sin markdown.",
            historial=[{"role": "user", "content": "Hola"}, {"role": "assistant", "content": "Buenas."}],
            model="gemini-3.8-flash",
        )

        assert res.texto == "Nikola Tesla fue un inventor e ingeniero."
        assert res.proveedor == "gemini_cli"
        assert res.sesion_id == "sess-123"
        assert res.modelo == "gemini-3.8-flash"
        args, kwargs = llamadas[0]
        assert "--skip-trust" in args
        assert "-o" in args and "json" in args
        assert "-m" in args and "gemini-3.8-flash" in args
        assert kwargs["env"]["GEMINI_CLI_TRUST_WORKSPACE"] == "true"
        assert "Responde breve sin markdown." in fake.stdin_received
        assert "¿Quién fue Nikola Tesla?" in fake.stdin_received
        assert "Usuario: Hola" in fake.stdin_received

    def test_vision_usa_directorio_de_imagen_y_arroba(self, tmp_path):
        img = tmp_path / "captura_pantalla.png"
        img.write_bytes(b"\x89PNG\r\n")
        llamadas = []
        fake = FakePopen(stdout=json.dumps({"response": "Veo un editor de código."}))

        def factory(args, **kwargs):
            llamadas.append((args, kwargs))
            return fake

        runner = CLIBrainRunner(gemini_cmd=["node", "gemini.js"], popen_factory=factory)
        res = runner.consultar_gemini("Describe la pantalla", image_path=str(img))

        assert res.texto == "Veo un editor de código."
        args, kwargs = llamadas[0]
        assert kwargs["cwd"] == str(tmp_path)
        idx_p = args.index("-p")
        assert args[idx_p + 1].startswith("@captura_pantalla.png ")

    def test_sin_binario_lanza_error_claro(self):
        runner = CLIBrainRunner(gemini_cmd=[])
        with pytest.raises(CLISinBinario):
            runner.consultar_gemini("hola")

    @pytest.mark.parametrize("stderr,tipo_error", [
        ("Error: User not logged in. Please sign in.", CLISinCredenciales),
        ("HTTP 429 RESOURCE_EXHAUSTED quota exceeded", CLILimiteExcedido),
        ("TypeError: fetch failed ENOTFOUND", CLISinConexion),
        ("Unexpected crash", ErrorCLI),
    ])
    def test_clasifica_errores_de_salida(self, stderr, tipo_error):
        fake = FakePopen(stdout="", stderr=stderr, returncode=1)
        runner = CLIBrainRunner(gemini_cmd=["gemini"], popen_factory=lambda *a, **kw: fake)
        with pytest.raises(tipo_error):
            runner.consultar_gemini("hola")

    def test_timeout_mata_proceso_y_lanza_cli_timeout(self):
        fake = FakePopen(timeout_on_communicate=True)
        runner = CLIBrainRunner(gemini_cmd=["gemini"], popen_factory=lambda *a, **kw: fake)
        with pytest.raises(CLITimeout):
            runner.consultar_gemini("hola", timeout=0.1)
        assert fake.terminated or fake.killed

    def test_cancelacion_en_vuelo(self):
        fake = FakePopen(stdout=json.dumps({"response": "tarde"}), delay=1.0)
        runner = CLIBrainRunner(gemini_cmd=["gemini"], popen_factory=lambda *a, **kw: fake)

        def cancelar_despues():
            time.sleep(0.05)
            runner.cancelar_activos()

        t = threading.Thread(target=cancelar_despues)
        t.start()
        with pytest.raises(CLICancelado):
            runner.consultar_gemini("hola")
        t.join()
        assert fake.terminated


class TestAgyCLI:
    def test_stream_json_reporta_progreso_y_devuelve_resultado(self, tmp_path):
        eventos = [
            json.dumps({"event": "init", "conversation_id": "conv-1", "init": {"cwd": str(tmp_path)}}) + "\n",
            json.dumps({"event": "step_update", "step_update": {
                "step_index": 1, "state": "ACTIVE", "step_type": "write_to_file"}}) + "\n",
            json.dumps({"event": "step_update", "step_update": {
                "step_index": 2, "state": "ACTIVE", "step_type": "run_command"}}) + "\n",
            json.dumps({"event": "step_update", "step_update": {
                "step_index": 3, "state": "ACTIVE", "step_type": "agent_response", "text_delta": "Listo."}}) + "\n",
            json.dumps({"event": "result", "result": {
                "conversation_id": "conv-1", "status": "SUCCESS", "response": "Listo, guardé el archivo."}}) + "\n",
        ]
        llamadas = []
        fake = FakePopen(stream_lines=eventos, returncode=0)

        def factory(args, **kwargs):
            llamadas.append((args, kwargs))
            return fake

        progreso = []
        extra = tmp_path / "apuntes"
        extra.mkdir()
        runner = CLIBrainRunner(agy_cmd=["agy.exe"], workspace_dir=str(tmp_path), popen_factory=factory)
        res = runner.consultar_agy(
            "Crea un guion en Word",
            system_prompt="Sé breve.",
            add_dirs=[str(extra)],
            mode="auto",
            effort="medium",
            model="gemini-4-neon-medium",
            on_progreso=lambda tipo, etq: progreso.append((tipo, etq)),
        )

        assert res.texto == "Listo, guardé el archivo."
        assert res.sesion_id == "conv-1"
        assert res.proveedor == "agy_cli"
        assert ("init", "Preparando entorno") in progreso
        assert ("write_to_file", "Creando archivo") in progreso
        assert ("run_command", "Ejecutando comando") in progreso
        args, kwargs = llamadas[0]
        assert "--disable-slash-commands" in args
        assert "--output-format" in args and "stream-json" in args
        assert "--mode" in args and "auto" in args
        assert "--effort" in args and "medium" in args
        assert "--add-dir" in args and str(extra) in args
        assert kwargs["cwd"] == str(tmp_path)

    def test_cancelar_agy_a_mitad_del_stream(self, tmp_path):
        eventos = [
            json.dumps({"event": "init", "conversation_id": "conv-2"}) + "\n",
            json.dumps({"event": "step_update", "step_update": {"state": "ACTIVE", "step_type": "run_command"}}) + "\n",
            json.dumps({"event": "result", "result": {"status": "SUCCESS", "response": "No debería llegar"}}) + "\n",
        ]
        fake = FakePopen(stream_lines=eventos, delay=0.12)
        runner = CLIBrainRunner(agy_cmd=["agy.exe"], workspace_dir=str(tmp_path), popen_factory=lambda *a, **kw: fake)

        def cancelar():
            time.sleep(0.05)
            runner.cancelar_activos()

        t = threading.Thread(target=cancelar)
        t.start()
        with pytest.raises(CLICancelado):
            runner.consultar_agy("Crea algo largo")
        t.join()
        assert fake.terminated

    def test_status_no_success_lanza_error(self, tmp_path):
        eventos = [
            json.dumps({"event": "result", "result": {"status": "ERROR", "error": "429 quota exceeded"}}) + "\n",
        ]
        fake = FakePopen(stream_lines=eventos, returncode=0)
        runner = CLIBrainRunner(agy_cmd=["agy.exe"], workspace_dir=str(tmp_path), popen_factory=lambda *a, **kw: fake)
        with pytest.raises(CLILimiteExcedido):
            runner.consultar_agy("hola")


def test_resolver_gemini_prefiere_node_y_bundle(tmp_path, monkeypatch):
    npm_dir = tmp_path / "npm"
    bundle = npm_dir / "node_modules" / "@google" / "gemini-cli" / "bundle" / "gemini.js"
    bundle.parent.mkdir(parents=True)
    bundle.write_text("// fake", encoding="utf-8")
    gemini_cmd = npm_dir / "gemini.cmd"
    gemini_cmd.write_text("@echo off", encoding="utf-8")
    node_exe = npm_dir / "node.exe"
    node_exe.write_bytes(b"")

    res = cli_brain.resolver_gemini_cmd(str(gemini_cmd))
    assert res == [str(node_exe), str(bundle)]


class TestIntegracionNucleo:
    def test_detector_peticion_agente(self):
        from tests import arnes

        n = arnes.nuevo_despachador()
        assert n._es_peticion_agente("genera un documento word con el guión y guárdalo en mi escritorio")
        assert n._es_peticion_agente("hazme un programa que cuente hasta 100 en números primos")
        assert not n._es_peticion_agente("quién fue nikola tesla")
        assert not n._es_peticion_agente("explícame qué es la corriente alterna")

    def test_separar_resumen_busqueda(self):
        from tests import arnes

        n = arnes.nuevo_despachador()
        quiere, limpio = n._separar_resumen_busqueda(
            "busca en mi navegador energía solar y hazme un resumen del tema",
            "busca en mi navegador energía solar y hazme un resumen del tema",
        )
        assert quiere is True
        assert limpio == "busca en mi navegador energía solar"

        quiere2, limpio2 = n._separar_resumen_busqueda(
            "busca en google recetas de pasta",
            "busca en google recetas de pasta",
        )
        assert quiere2 is False
        assert limpio2 == "busca en google recetas de pasta"

    def test_invalidar_turno_cancela_cli_activo_y_resetea_estado_ia(self):
        from unittest.mock import Mock
        from tests import arnes

        n = arnes.nuevo_despachador()
        cancelar = Mock(return_value=1)
        n.brain = type("BrainStub", (), {"cancelar_activo": cancelar})()
        estados = []
        n.ia_estado_signal = type("Sig", (), {"emit": lambda self, e, d: estados.append((e, d))})()

        with n._pensando_con_ia(modo="trabajando", detalle="Creando archivo"):
            assert estados[-1] == ("trabajando", "Creando archivo")
            n._invalidar_turno()

        cancelar.assert_called_once()
        assert estados[-1] == ("inactivo", "")

