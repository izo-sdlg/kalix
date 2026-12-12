"""Panel, rutas y recursos: pruebas aisladas, sin servicios ni datos personales."""
import ast
import os
from pathlib import Path
import sys
import threading
import time
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PyQt6.QtCore import QObject, pyqtSignal, QTimer
from PyQt6.QtWidgets import QApplication
from kalix_paths import data_path


def metodos(archivo, clase, nombres, **entorno):
    arbol = ast.parse((RAIZ / archivo).read_text(encoding="utf-8-sig"))
    nodo = next(n for n in arbol.body if isinstance(n, ast.ClassDef) and n.name == clase)
    funciones = [n for n in nodo.body if isinstance(n, ast.FunctionDef) and n.name in nombres]
    espacio = {"threading": threading, "os": os, "data_path": data_path, **entorno}
    exec(compile(ast.Module(body=funciones, type_ignores=[]), archivo, "exec"), espacio)
    return {n.name: espacio[n.name] for n in funciones}


@pytest.fixture
def app():
    return QApplication.instance() or QApplication([])


def esperar_ui(app, condicion):
    limite = time.monotonic() + 2
    while not condicion() and time.monotonic() < limite:
        app.processEvents()
        time.sleep(.002)
    assert condicion()


class Campo:
    def __init__(self, valor):
        self.valor = valor
        self.hilos = []
    def text(self):
        self.hilos.append(threading.get_ident())
        return self.valor
    currentText = text
    value = text
    def setText(self, valor):
        self.hilos.append(threading.get_ident())
        self.valor = valor
    setCurrentText = setText
    def clear(self):
        self.hilos.append(threading.get_ident())
    def addItems(self, valores):
        self.hilos.append(threading.get_ident())
    def setEnabled(self, valor):
        self.hilos.append(threading.get_ident())


@pytest.mark.parametrize("operacion", ["ollama", "voces", "google"])
def test_consultas_lentas_dejan_qt_responder_y_actualizan_solo_desde_ui(app, monkeypatch, operacion):
    entrada, liberar = threading.Event(), threading.Event()
    llamadas_ui = []
    hilos_consulta = []
    def consultar(*args, **kwargs):
        hilos_consulta.append(threading.get_ident())
        entrada.set()
        assert liberar.wait(2)
        return (True, "Conectado") if operacion == "google" else ["es-MX-Prueba", "modelo"]
    mensajes = SimpleNamespace(
        StandardButton=SimpleNamespace(Yes=1, No=2), question=lambda *a: 1,
        information=lambda *a: llamadas_ui.append(threading.get_ident()),
        warning=lambda *a: llamadas_ui.append(threading.get_ident()),
        critical=lambda *a: llamadas_ui.append(threading.get_ident()))
    router = type("Router", (), {"listar_modelos_ollama": consultar,
                                "sin_uso": consultar})
    monkeypatch.setitem(sys.modules, "llm_router", SimpleNamespace(LLMRouter=router))
    nombres = {"_en_segundo_plano", "_finalizar_operacion", "_detectar_modelos_ollama", "_mostrar_modelos_ollama",
               "_cargar_voces_en_vivo", "_mostrar_voces", "_conectar_google", "_mostrar_conexion_google",
               "_texto_estado_google"}
    funciones = metodos("kalix_settings.py", "SettingsWindow", nombres,
                         QMessageBox=mensajes, VoiceEngine=SimpleNamespace(listar_voces=consultar))
    clase = type("PanelAislado", (QObject,), {"operacion_finalizada": pyqtSignal(object, object, object), **funciones})
    panel = clase()
    panel.operacion_finalizada.connect(panel._finalizar_operacion)
    campos = ["input_openai", "input_ollama", "combo_modelo_openai", "combo_modelo_ollama",
              "combo_voz", "btn_cargar_voces", "btn_conectar_google", "lbl_estado_google"]
    for campo in campos:
        setattr(panel, campo, Campo("modelo"))
    panel.main_window = SimpleNamespace(neural=SimpleNamespace(google=SimpleNamespace(
        reautorizar=consultar, estado_conexion=lambda: "Conectado")))
    metodo = {"ollama": "_detectar_modelos_ollama",
              "voces": "_cargar_voces_en_vivo", "google": "_conectar_google"}[operacion]
    hilo = getattr(panel, metodo)()
    try:
        assert entrada.wait(1)
        ticks = []
        QTimer.singleShot(0, lambda: ticks.append(True))
        esperar_ui(app, lambda: bool(ticks))
        assert not llamadas_ui
    finally:
        liberar.set()
        hilo.join(2)
    esperar_ui(app, lambda: bool(llamadas_ui))
    actual = threading.get_ident()
    assert all(h != actual for h in hilos_consulta)
    assert llamadas_ui == [actual]
    assert all(h == actual for campo in campos for h in getattr(panel, campo).hilos)


def test_preview_captura_opciones_sin_restaurar_config_guardada():
    peticiones = []
    motor = SimpleNamespace(voz_neuronal="guardada", tts_rate=10, tts_volume=20, habilitada=False,
                            probar_voz=lambda *opciones: peticiones.append(opciones))
    funciones = metodos("kalix_settings.py", "SettingsWindow", {"_probar_voz"}, QMessageBox=Mock())
    trabajos = []
    panel = SimpleNamespace(main_window=SimpleNamespace(neural=SimpleNamespace(voice=motor)),
                            combo_voz=Campo("preview"), rate_slider=Campo(30), vol_slider=Campo(40),
                            _en_segundo_plano=lambda f, cb: trabajos.append(f))
    funciones["_probar_voz"](panel)
    panel.combo_voz.valor = "otra"
    motor.voz_neuronal, motor.tts_rate, motor.tts_volume, motor.habilitada = "nueva", 50, 60, True
    trabajos[0]()
    assert peticiones[0][1:] == ("preview", 30, 40)
    assert (motor.voz_neuronal, motor.tts_rate, motor.tts_volume, motor.habilitada) == ("nueva", 50, 60, True)


def test_catalogo_tardio_no_muestra_dialogos_tras_cerrar_panel():
    funciones = metodos("kalix_settings.py", "SettingsWindow", {"_finalizar_operacion", "_cerrar_consultas"})
    panel = SimpleNamespace(_panel_cerrado=False)
    callback = Mock()
    funciones["_cerrar_consultas"](panel, 0)
    funciones["_finalizar_operacion"](panel, callback, ["modelo"], None)
    callback.assert_not_called()


def test_guardar_aplica_carpeta_y_limites_en_instancias_existentes(tmp_path):
    from dev_agent import DevAgent
    from autopilot_engine import AutopilotEngine
    dev = DevAgent(str(tmp_path / "antes"), str(tmp_path / "backups"), timeout=15)
    piloto = AutopilotEngine(Mock(), tope_seguridad=100)
    valores = {("Automation", "script_timeout"): 7, ("Automation", "autopilot_max_loops"): 4}
    panel = SimpleNamespace(main_window=SimpleNamespace(neural=SimpleNamespace(dev_agent=dev, autopilot=piloto)),
                            config=SimpleNamespace(get=lambda *clave: valores.get(clave)),
                            current_scripts_folder=str(tmp_path / "despues"))
    funcion = metodos("kalix_settings.py", "SettingsWindow", {"_aplicar_en_caliente"})["_aplicar_en_caliente"]
    resumen = funcion(panel)
    assert dev.timeout == 7 and piloto.tope_seguridad == 4
    assert Path(dev.scripts_dir) == tmp_path / "despues"
    assert Path(dev.scripts_dir).is_dir()
    assert "scripts" in resumen and "piloto" in resumen


def test_inventario_y_iot_comparten_datos_al_cambiar_cwd(tmp_path, monkeypatch):
    import kalix_paths
    from inventory_manager import InventoryManager
    from iot_controller import IoTController
    datos, fuera = tmp_path / "datos", tmp_path / "fuera"
    datos.mkdir(); fuera.mkdir()
    monkeypatch.setattr(kalix_paths, "data_root", lambda: datos)
    primero = InventoryManager()
    primero.agregar_item("tornillos", 3)
    iot = IoTController()
    monkeypatch.chdir(fuera)
    segundo = InventoryManager()
    assert segundo.buscar_item("tornillos")[0][1] == 3
    assert segundo.db_path == primero.db_path == str(datos / "kalix_logic.db")
    assert IoTController().config_file == iot.config_file == str(datos / "iot_devices.json")
    assert not list(fuera.iterdir())


def test_spec_empaqueta_gestos_y_busqueda_frozen_encuentra_recurso(tmp_path, monkeypatch):
    import kalix_paths
    paquete = tmp_path / "bundle"
    modelo = paquete / "modelos" / "gesture_recognizer.task"
    modelo.parent.mkdir(parents=True)
    modelo.write_bytes(b"modelo de prueba")
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "_MEIPASS", str(paquete), raising=False)
    assert (kalix_paths.project_root() / "modelos" / modelo.name).is_file()
    arbol = ast.parse((RAIZ / "KALIX.spec").read_text(encoding="utf-8-sig"))
    # Ejecuta la preparación real de datas, sin construir el ejecutable.
    cuerpo = arbol.body[2:next(i for i,n in enumerate(arbol.body) if isinstance(n,ast.Assign)
                         and any(isinstance(t,ast.Name) and t.id == "binaries" for t in n.targets))]
    biblioteca = tmp_path / "faster_whisper"
    vad = biblioteca / "assets" / "silero_vad_v6.onnx"
    vad.parent.mkdir(parents=True)
    vad.write_bytes(b"VAD de prueba")
    daniela = paquete / "modelos" / "voz-daniela"
    daniela.mkdir(parents=True)
    for nombre in ("es_AR-daniela-high.onnx", "es_AR-daniela-high.onnx.json", "MODEL_CARD"):
        (daniela / nombre).write_bytes(b"voz daniela")
    espacio = {
        "Path": Path, "SPECPATH": str(paquete),
        "collect_data_files": lambda *a, **k: [("piper_data", "piper/espeak-ng-data")],
        "get_package_paths": lambda nombre: (str(tmp_path), str(biblioteca)),
    }
    exec(compile(ast.Module(body=cuerpo, type_ignores=[]), "KALIX.spec", "exec"), espacio)
    assert (str(modelo), "modelos") in espacio["datas"]
    assert (str(vad), "faster_whisper/assets") in espacio["datas"]
    assert (str(daniela / "es_AR-daniela-high.onnx"), "modelos/voz-daniela") in espacio["datas"]
    vad.unlink()
    with pytest.raises(FileNotFoundError, match="modelo VAD"):
        exec(compile(ast.Module(body=cuerpo, type_ignores=[]), "KALIX.spec", "exec"), espacio)


def test_ajustes_antigravity_aplican_en_caliente_snapshot_y_restablecer(app, tmp_path, monkeypatch):
    import kalix_paths
    from config_manager import ConfigManager
    from kalix_settings import SettingsWindow
    from voice_engine import VoiceEngine

    monkeypatch.setattr(kalix_paths, "data_root", lambda: tmp_path)
    monkeypatch.setattr(VoiceEngine, "listar_microfonos", staticmethod(lambda: []))
    runner = SimpleNamespace(_workspace_dir=None)
    brain = SimpleNamespace(
        agy_fast_model="gemini-4-hydrogen-low",
        agy_model="",
        agy_effort="medium",
        default_provider="agy_cli",
        default_model="gemini-4-hydrogen-low",
        cli_runner=runner,
        aplicar_personalidad=Mock(return_value=False),
    )
    ventana_falsa = SimpleNamespace(
        modo_isla=True,
        neural=SimpleNamespace(config=ConfigManager(), brain=brain),
    )
    panel = SettingsWindow(ventana_falsa)
    try:
        snap = panel._snapshot_reinicio()
        for clave in ("agy_fast_model", "agy_model", "agy_effort", "agent_workspace"):
            assert clave in snap

        panel.input_agy_fast_model.setText("modelo-rapido-nuevo")
        panel.input_agy_model.setText("modelo-agente-nuevo")
        panel.combo_effort_agy.setCurrentIndex(panel.combo_effort_agy.findData("high"))
        panel.input_workspace_agente.setText(str(tmp_path / "mi_ws"))

        panel.config.set_many({
            "IA": {"agy_fast_model": "modelo-rapido-nuevo", "agy_model": "modelo-agente-nuevo", "agy_effort": "high"},
            "Paths": {"agent_workspace": str(tmp_path / "mi_ws")},
        })
        resumen = panel._aplicar_en_caliente()
        assert "Antigravity CLI" in resumen
        assert panel._agy_aplicado_en_caliente is True
        assert brain.agy_fast_model == "modelo-rapido-nuevo"
        assert brain.agy_model == "modelo-agente-nuevo"
        assert brain.agy_effort == "high"
        assert runner._workspace_dir == str(tmp_path / "mi_ws")

        panel._restablecer_ia()
        assert panel.input_agy_fast_model.text() == "gemini-4-hydrogen-low"
        assert panel.input_agy_model.text() == ""
        assert panel.combo_effort_agy.currentData() == "medium"
        assert panel.input_workspace_agente.text() == ""

        # En modo isla, spin_umbral no queda aplastado a 34 px y el botón Google mantiene texto corto.
        import kalix_settings
        monkeypatch.setattr(kalix_settings.QMessageBox, "information", lambda *a, **k: None)
        panel.show()
        panel._ir_a_seccion(2)
        app.processEvents()
        assert panel.spin_umbral.width() >= 150
        panel._mostrar_conexion_google((True, "OK"), None)
        assert panel.btn_conectar_google.text() == "Conectar cuenta"
    finally:
        panel.close()
        panel.deleteLater()
        app.processEvents()


def test_medir_ruido_eco_y_ofrecer_reinicio_seguros_al_cerrar(app, tmp_path, monkeypatch):
    import kalix_paths
    import kalix_settings
    from kalix_settings import SettingsWindow
    from voice_engine import VoiceEngine

    monkeypatch.setattr(kalix_paths, "data_root", lambda: tmp_path)
    monkeypatch.setattr(VoiceEngine, "listar_microfonos", staticmethod(lambda: []))
    ventana_falsa = SimpleNamespace(reiniciar_kalix=lambda: False)
    panel = SettingsWindow(ventana_falsa)
    try:
        panel._panel_cerrado = True
        panel.spin_umbral.setValue(123)
        panel._mostrar_ruido(500.0, "")
        panel._mostrar_eco(300.0, 450.0, "")
        assert panel.spin_umbral.value() == 123

        critico = Mock()
        monkeypatch.setattr(kalix_settings.QMessageBox, "critical", critico)

        class DialogoFake:
            class ButtonRole:
                AcceptRole = 0
                RejectRole = 1
            class Icon:
                Question = 0
            def __init__(self, parent=None):
                self._btn = None
            def setWindowTitle(self, *a): pass
            def setIcon(self, *a): pass
            def setText(self, *a): pass
            def setInformativeText(self, *a): pass
            def addButton(self, texto, rol):
                obj = object()
                if "Reiniciar" in texto:
                    self._btn = obj
                return obj
            def setDefaultButton(self, b): pass
            def exec(self): return 0
            def clickedButton(self): return self._btn

        DialogoFake.critical = critico
        DialogoFake.warning = Mock()
        monkeypatch.setattr(kalix_settings, "QMessageBox", DialogoFake)
        panel._ofrecer_reinicio("Aplicado.")
        critico.assert_called_once()
        # No pasa el diálogo recién aceptado (panel) como padre del QMessageBox.
        assert critico.call_args.args[0] is not panel
    finally:
        panel.close()
        panel.deleteLater()
        app.processEvents()
