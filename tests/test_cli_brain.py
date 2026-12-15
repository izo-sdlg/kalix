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
        assert "--dangerously-skip-permissions" in args
        assert "--mode" not in args
        assert "--effort" in args and "medium" in args
        assert "--add-dir" in args and str(extra) in args
        assert kwargs["cwd"] == str(tmp_path)

    def test_modo_plan_y_step_tool_name_en_agy_1_5(self, tmp_path):
        eventos = [
            json.dumps({"event": "init", "conversation_id": "conv-tool"}) + "\n",
            json.dumps({"event": "step_update", "step_update": {
                "step_index": 1, "state": "ACTIVE", "step_type": "tool",
                "tool_name": "write_file"}}) + "\n",
            json.dumps({"event": "result", "result": {
                "conversation_id": "conv-tool", "status": "SUCCESS", "response": "Hecho."}}) + "\n",
        ]
        llamadas = []
        fake = FakePopen(stream_lines=eventos, returncode=0)

        def factory(args, **kwargs):
            llamadas.append(args)
            return fake

        progreso = []
        runner = CLIBrainRunner(agy_cmd=["agy.exe"], workspace_dir=str(tmp_path), popen_factory=factory)
        res = runner.consultar_agy(
            "Solo consulta",
            mode="plan",
            on_progreso=lambda tipo, etq: progreso.append((tipo, etq)),
        )
        assert res.texto == "Hecho."
        assert ("write_file", "Creando archivo") in progreso
        assert "--mode" in llamadas[0] and "plan" in llamadas[0]
        assert "--dangerously-skip-permissions" not in llamadas[0]

    def test_respuesta_vacia_incluye_stderr_en_error(self, tmp_path):
        eventos = [
            json.dumps({"event": "init", "conversation_id": "conv-empty"}) + "\n",
        ]
        fake = FakePopen(
            stream_lines=eventos,
            stderr="warning: permission denied in headless mode",
            returncode=0,
        )
        runner = CLIBrainRunner(agy_cmd=["agy.exe"], workspace_dir=str(tmp_path), popen_factory=lambda *a, **kw: fake)
        with pytest.raises(ErrorCLI) as info:
            runner.consultar_agy("crea snake.html")
        assert "permission denied" in str(info.value)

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


class TestIntegracionNucleo:
    def test_detector_peticion_agente(self):
        from tests import arnes

        n = arnes.nuevo_despachador()
        assert n._es_peticion_agente("genera un documento word con el guión y guárdalo en mi escritorio")
        assert n._es_peticion_agente("hazme un programa que cuente hasta 100 en números primos")
        assert n._es_peticion_agente("programa el juego de snake en un html y correrlo")
        assert n._es_peticion_agente("programa el juego de snake")
        assert n._es_peticion_agente("crea una página web con un contador")
        assert n._es_peticion_agente("edita el archivo snake.html y cambia el color")
        assert not n._es_peticion_agente("quién fue nikola tesla")
        assert not n._es_peticion_agente("explícame qué es la corriente alterna")
        assert not n._es_peticion_agente("explícame qué es html")
        assert not n._es_peticion_agente("qué es un programa en python")

    def test_abrir_archivos_escritorio_por_tipo_y_nombre_con_guion_bajo(self, tmp_path, monkeypatch):
        from unittest.mock import Mock
        from file_reader import FileReader
        from tests import arnes

        escritorio = tmp_path / "Desktop"
        escritorio.mkdir()
        doc = escritorio / "Nikola_Tesla.docx"
        doc.write_bytes(b"PK\x03\x04")
        # Archivo temporal de bloqueo de Word que debe ignorarse
        (escritorio / "~$Nikola_Tesla.docx").write_bytes(b"lock")

        lector = FileReader()
        lector.user_home = str(tmp_path)
        lector.search_dirs = [str(escritorio)]

        n = arnes.nuevo_despachador()
        n.file_reader = lector
        n._responder = Mock()
        abiertos = []
        import kalix_neural
        monkeypatch.setattr(kalix_neural.os, "startfile", lambda ruta: abiertos.append(ruta), raising=False)

        assert n._h_leer_o_abrir_archivo(
            "abre el archivo word que está en mi escritorio",
            "abre el archivo word que está en mi escritorio",
        ) is True
        assert abiertos[-1] == str(doc)

        assert n._h_leer_o_abrir_archivo(
            "abre el archivo nikola tesla que está en mi escritorio",
            "abre el archivo nikola tesla que está en mi escritorio",
        ) is True
        assert abiertos[-1] == str(doc)

        # También si el usuario dice "abre nikola tesla que está en mi escritorio" sin decir "el archivo"
        n.manos = Mock()
        n.manos.abrir_programa.return_value = "No encontré 'nikola tesla que está en mi escritorio' en el sistema."
        assert n._h_abrir_programa(
            "abre nikola tesla que está en mi escritorio",
            "abre nikola tesla que está en mi escritorio",
        ) is True
        assert abiertos[-1] == str(doc)

    def test_agente_autoabre_archivo_creado_cuando_se_pide_correrlo(self, tmp_path, monkeypatch):
        from unittest.mock import Mock
        from tests import arnes
        import kalix_neural

        n = arnes.nuevo_despachador()
        n._turno = 1
        n._pensando_turno = None
        n._responder = Mock()
        n.terminal_signal = Mock()
        n.widget_signal = Mock()
        n.ia_estado_signal = Mock()

        def fake_ejecutar(prompt, cwd=None, mode="auto", on_progreso=None):
            (tmp_path / "snake.html").write_text("<html>snake</html>", encoding="utf-8")
            return "Listo, creé snake.html."

        n.brain = Mock()
        n.brain.cli_runner = Mock(workspace_agy=lambda: str(tmp_path))
        n.brain.ejecutar_tarea_agente.side_effect = fake_ejecutar

        abiertos = []
        monkeypatch.setattr(kalix_neural.os, "startfile", lambda ruta: abiertos.append(ruta), raising=False)

        assert n._ejecutar_con_agente(
            "programa el juego de snake en un html y correrlo",
            "programa el juego de snake en un html y correrlo",
        ) is True
        assert abiertos == [str(tmp_path / "snake.html")]

    def test_buscar_archivo_sin_decir_lugar_y_en_subcarpeta_nombrada(self, tmp_path, monkeypatch):
        from unittest.mock import Mock
        from file_reader import FileReader
        from tests import arnes
        import kalix_neural

        docs = tmp_path / "Documents"
        uni = docs / "Universidad"
        uni.mkdir(parents=True)
        tesis = uni / "Tesis_Final.docx"
        tesis.write_bytes(b"PK\x03\x04")
        otro = docs / "borrador.txt"
        otro.write_text("hola", encoding="utf-8")

        lector = FileReader()
        lector.user_home = str(tmp_path)
        lector.search_dirs = [str(docs)]

        n = arnes.nuevo_despachador()
        n.file_reader = lector
        n._responder = Mock()
        abiertos = []
        monkeypatch.setattr(kalix_neural.os, "startfile", lambda ruta: abiertos.append(ruta), raising=False)

        # Sin decir dónde está: lo busca en subcarpetas
        assert n._h_leer_o_abrir_archivo(
            "abre el archivo tesis final",
            "abre el archivo tesis final",
        ) is True
        assert abiertos[-1] == str(tesis)

        # Diciendo una carpeta cualquiera nombrada por el usuario
        assert n._h_leer_o_abrir_archivo(
            "abre el archivo tesis final que está en la carpeta universidad",
            "abre el archivo tesis final que está en la carpeta universidad",
        ) is True
        assert abiertos[-1] == str(tesis)

    def test_abrir_archivo_y_acto_seguido_cierralo(self, tmp_path, monkeypatch):
        from unittest.mock import Mock
        from file_reader import FileReader
        from tests import arnes
        import kalix_neural

        escritorio = tmp_path / "Desktop"
        escritorio.mkdir()
        doc = escritorio / "Nikola_Tesla.docx"
        doc.write_bytes(b"PK\x03\x04")
        html = escritorio / "snake.html"
        html.write_text("<html></html>", encoding="utf-8")

        lector = FileReader()
        lector.user_home = str(tmp_path)
        lector.search_dirs = [str(escritorio)]

        n = arnes.nuevo_despachador()
        n.file_reader = lector
        n._responder = Mock()
        n.ui_nativa = Mock()
        n.ui_nativa.cerrar_ventana.return_value = "Cerrando 'Nikola_Tesla - Word'."
        n.manos = Mock()
        monkeypatch.setattr(kalix_neural.os, "startfile", lambda ruta: None, raising=False)

        # 1) Abre el Word y luego dice "ciérralo" -> envía WM_CLOSE limpio a esa ventana
        assert n._h_leer_o_abrir_archivo(
            "abre el archivo nikola tesla",
            "abre el archivo nikola tesla",
        ) is True
        assert n._h_cerrar_programa("ciérralo", "ciérralo") is True
        n.ui_nativa.cerrar_ventana.assert_called_once_with("Nikola_Tesla")

        # 2) Abre snake.html y luego dice "ciérralo" -> cierra solo la pestaña
        n.ui_nativa.enfocar_ventana.return_value = "Ventana 'snake - Opera' al frente."
        assert n._h_leer_o_abrir_archivo(
            "abre el archivo snake",
            "abre el archivo snake",
        ) is True
        assert n._h_cerrar_programa("ciérralo", "ciérralo") is True
        n.manos.ejecutar_atajo.assert_called_once_with("cerrar pestaña")

    def test_cierra_word_y_xournal_usan_cierre_suave_y_respaldo_por_ventana(self):
        from types import SimpleNamespace
        from unittest.mock import Mock
        from system_controller import SystemController
        from tests import arnes

        sc = object.__new__(SystemController)
        sc._run_oculto = Mock(return_value=SimpleNamespace(returncode=0))
        res = sc.cerrar_programa("word")
        assert "He cerrado word" in res
        assert sc._run_oculto.call_args.args[0] == ["taskkill", "/IM", "winword.exe"]

        res_x = sc.cerrar_programa("xournal++")
        assert "He cerrado xournal++" in res_x
        assert sc._run_oculto.call_args.args[0] == ["taskkill", "/IM", "xournalpp.exe"]

        # Si el proceso no coincide con el .exe, intenta cerrar la ventana por título
        n = arnes.nuevo_despachador()
        n.manos = Mock()
        n.manos.cerrar_programa.return_value = "No encontré ningún proceso activo llamado visor raro."
        n.ui_nativa = Mock()
        n.ui_nativa.cerrar_ventana.return_value = "Cerrando 'Visor Raro'."
        n.terminal_signal = Mock()
        n._h_cerrar_programa("cierra visor raro", "cierra visor raro")
        n.ui_nativa.cerrar_ventana.assert_called_once_with("visor raro")
        assert "Cerrando 'Visor Raro'." in n.terminal_signal.emit.call_args.args[0]

    def test_mira_mi_segunda_pantalla_captura_monitor_2(self):
        from unittest.mock import Mock
        from tests import arnes

        n = arnes.nuevo_despachador()
        intencion = n.registro.resolver("mira mi segunda pantalla y dime que tengo abierto")
        assert intencion is not None and intencion.id == "mira_mi_pantalla"

        n._turno = 1
        n._pensando_turno = None
        n._responder = Mock()
        n.terminal_signal = Mock()
        n.widget_signal = Mock()
        n.ia_estado_signal = Mock()
        n.vision = Mock()
        n.vision.capture_screen.return_value = "C:/tmp/pantalla2.png"
        n.brain = Mock()
        n.brain.query_vision.return_value = "Veo Xournal abierto en tu segunda pantalla."

        n._h_mira_mi_pantalla(
            "mira mi segunda pantalla y dime que tengo abierto",
            "mira mi segunda pantalla y dime que tengo abierto",
        )
        n.vision.capture_screen.assert_called_once_with(2)
        assert n._resolver_pantalla_objetivo("mira todas las pantallas")[0] == 0

    def test_abrir_paint_y_apps_uwp_desde_start_apps(self, monkeypatch):
        from types import SimpleNamespace
        from unittest.mock import Mock
        import system_controller
        from system_controller import SystemController

        abiertos = []
        monkeypatch.setattr(system_controller.os, "startfile", lambda ruta: abiertos.append(ruta), raising=False)

        sc = object.__new__(SystemController)
        sc._buscar_en_menu_inicio = Mock(return_value=None)
        sc._run_oculto = Mock(return_value=SimpleNamespace(
            returncode=0,
            stdout=json.dumps([
                {"Name": "Paint", "AppID": "Microsoft.Paint_8wekyb3d8bbwe!App"},
                {"Name": "Xournal++", "AppID": "{GUID}\\Xournal++\\bin\\xournalpp-wrapper.exe"},
            ]),
        ))

        assert "Paint" in sc.abrir_programa("paint")
        assert abiertos[-1] == "mspaint.exe"

        assert "ejecutada con éxito" in sc.abrir_programa("xournal++")
        assert abiertos[-1] == r"shell:AppsFolder\{GUID}\Xournal++\bin\xournalpp-wrapper.exe"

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


class TestRobustezWindowsCLI:
    def test_prompt_mayor_a_32kb_usa_archivo_temporal_y_limpia(self, tmp_path):
        eventos = [
            json.dumps({"event": "result", "result": {"status": "SUCCESS", "response": "Procesado."}}) + "\n",
        ]
        capturado = []
        fake = FakePopen(stream_lines=eventos, returncode=0)

        def factory(args, **kwargs):
            idx_add = args.index("--add-dir")
            tmp_dir = Path(args[idx_add + 1])
            archivo = tmp_dir / "prompt.txt"
            capturado.append((list(args), tmp_dir, archivo.read_text(encoding="utf-8")))
            return fake

        prompt_grande = "A" * 35000
        runner = CLIBrainRunner(agy_cmd=["agy.exe"], workspace_dir=str(tmp_path), popen_factory=factory)
        res = runner.consultar_agy(prompt_grande)
        assert res.texto == "Procesado."
        args, tmp_dir, contenido = capturado[0]
        assert len(subprocess.list2cmdline(args)) < 4000
        assert prompt_grande in contenido
        assert not tmp_dir.exists()
        assert fake.stderr.closed

    def test_winerror_206_no_se_clasifica_como_sin_binario(self, tmp_path):
        def explotar(*args, **kwargs):
            err = OSError(2, "El nombre del archivo o la extensión es demasiado largo")
            err.winerror = 206
            raise err

        runner = CLIBrainRunner(agy_cmd=["agy.exe"], workspace_dir=str(tmp_path), popen_factory=explotar)
        with pytest.raises(ErrorCLI) as info:
            runner.consultar_agy("hola")
        assert not isinstance(info.value, CLISinBinario)

    def test_matar_proceso_invoca_taskkill_arbol_antes_de_terminate(self, monkeypatch):
        orden = []

        class ProcRealSimulado:
            _forzar_taskkill = True
            pid = 43210

            def __init__(self):
                self._muerto = False

            def poll(self):
                return 0 if self._muerto else None

            def terminate(self):
                orden.append("terminate")
                self._muerto = True

            def wait(self, timeout=None):
                return 0

            def kill(self):
                orden.append("kill")
                self._muerto = True

        def fake_run(cmd, **kwargs):
            orden.append(cmd)
            proc._muerto = True

        proc = ProcRealSimulado()
        monkeypatch.setattr(cli_brain.subprocess, "run", fake_run)
        cli_brain._matar_proceso(proc)
        assert orden == [["taskkill", "/T", "/F", "/PID", "43210"]]

