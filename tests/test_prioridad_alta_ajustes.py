"""K60: ajustes activos y privacidad con instancias reales y colaboradores aislados."""
import contextlib
import copy
import builtins
import json
import os
from pathlib import Path
import threading
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from test_prioridad_media_ajustes import metodos
from config_manager import ConfigManager
from terminal_agent import TerminalAgent


@pytest.fixture
def ajustes(tmp_path):
    ruta = tmp_path / "config_prueba.json"
    original = ConfigManager(ruta)
    editor = ConfigManager(ruta)
    funciones = metodos("kalix_neural.py", "NeuralThread", {
        "_chat_con_ia", "_guardar_conversacion_si_permitida", "_turno_vigente",
        "_pensando_con_ia", "_h_confirmar_comando", "_h_confirmar"},
        contextlib=contextlib)
    clase = type("NucleoAislado", (), funciones)
    neural = clase()
    neural.config = original
    neural.running = True
    neural._turno = 1
    neural._pensando_turno = None
    neural.terminal_signal = SimpleNamespace(emit=Mock())
    neural._responder = Mock()
    neural._aviso_de_cerebro = Mock(return_value="")
    neural._excusa_de_ia = Mock(return_value="fallo de prueba")
    neural.brain = SimpleNamespace(generate=Mock(return_value="Respuesta retenida"),
        memory=SimpleNamespace(guardar_conversacion=Mock()),
        personalidad_nombre="Prueba", ultimo_proveedor="gemini",
        aplicar_personalidad=Mock(return_value=False))
    neural.terminal = TerminalAgent(nivel_seguridad="normal")
    neural.terminal._ejecutar_real = Mock(return_value="EJECUTADO")
    funcion_panel = metodos("kalix_settings.py", "SettingsWindow", {"_aplicar_en_caliente"})["_aplicar_en_caliente"]
    panel = SimpleNamespace(config=editor, main_window=SimpleNamespace(neural=neural))

    def guardar(cambios):
        editor.set_many(cambios)
        return funcion_panel(panel)
    return neural, editor, guardar


def test_dos_configmanager_publican_ajustes_en_la_instancia_compartida(ajustes):
    neural, editor, guardar = ajustes
    compartida = neural.config
    assert editor is not compartida
    assert compartida.get("System", "security_level") == "normal"
    assert compartida.get("IA", "save_history") is True
    resumen = guardar({"System": {"security_level": "estricto"},
                       "IA": {"save_history": False},
                       "Automation": {"confirm_destructive": False, "confirm_timeout": 17}})
    assert neural.config is compartida
    assert compartida.get("System", "security_level") == "estricto"
    assert neural.terminal.nivel_seguridad == "estricto"
    assert compartida.get("IA", "save_history") is False
    assert compartida.get("Automation", "confirm_destructive") is False
    assert compartida.get("Automation", "confirm_timeout") == 17
    assert "seguridad, privacidad y confirmaciones" in resumen


@pytest.mark.parametrize("generico", [False, True])
def test_confirmacion_revalida_nivel_del_config_compartido(ajustes, generico):
    neural, _, guardar = ajustes
    assert neural.terminal.ejecutar("del documento_ficticio.txt")[0] == "confirmar"
    guardar({"System": {"security_level": "estricto"}})
    # Simula un atributo cacheado desfasado: el handler debe releer config.
    neural.terminal.nivel_seguridad = "normal"
    confirmar = neural._h_confirmar if generico else neural._h_confirmar_comando
    confirmar("confirmar", "confirmar")
    assert neural.terminal.nivel_seguridad == "estricto"
    neural.terminal._ejecutar_real.assert_not_called()
    assert not neural.terminal.hay_pendiente()
    assert "estricto" in neural._responder.call_args.args[0].lower()


def instalar_hilos_retenidos(neural):
    trabajos = []

    class HiloRetenido:
        def __init__(self, target, args, daemon):
            self.target, self.args = target, args
        def start(self):
            trabajos.append((self.target, self.args))
    neural._chat_con_ia.__func__.__globals__["threading"] = SimpleNamespace(Thread=HiloRetenido)
    return trabajos


def test_consulta_iniciada_antes_de_desactivar_historial_no_se_archiva(ajustes):
    neural, _, guardar = ajustes
    trabajos = instalar_hilos_retenidos(neural)
    entrada, liberar = threading.Event(), threading.Event()
    resultado = []

    def generar(**kwargs):
        entrada.set()
        assert liberar.wait(3)
        return "Respuesta retenida"
    neural.brain.generate.side_effect = generar
    hilo = threading.Thread(target=lambda: resultado.append(neural._chat_con_ia("Consulta previa")))
    hilo.start()
    try:
        assert entrada.wait(2)
        guardar({"IA": {"save_history": False}})
    finally:
        liberar.set()
        hilo.join(3)
    assert not hilo.is_alive() and resultado == [True]
    neural._responder.assert_called_once()
    assert not trabajos
    neural.brain.memory.guardar_conversacion.assert_not_called()


@pytest.mark.parametrize("detener", [False, True])
def test_hilo_de_historial_encolado_revalida_privacidad_y_running(ajustes, detener):
    neural, _, guardar = ajustes
    trabajos = instalar_hilos_retenidos(neural)
    assert neural._chat_con_ia("Consulta anterior")
    assert len(trabajos) == 1
    if detener:
        neural.running = False
    else:
        guardar({"IA": {"save_history": False}})
    target, args = trabajos[0]
    target(*args)
    neural.brain.memory.guardar_conversacion.assert_not_called()


def test_historial_habilitado_preserva_persistencia(ajustes):
    neural, _, _ = ajustes
    trabajos = instalar_hilos_retenidos(neural)
    assert neural._chat_con_ia("Consulta permitida")
    target, args = trabajos[0]
    target(*args)
    neural.brain.memory.guardar_conversacion.assert_called_once_with(
        "Consulta permitida", "Respuesta retenida")


def test_fallo_reload_se_propaga_sin_anunciar_aplicacion():
    aplicar = metodos("kalix_settings.py", "SettingsWindow", {"_aplicar_en_caliente"})["_aplicar_en_caliente"]
    neural = SimpleNamespace(config=SimpleNamespace(load_config=Mock(side_effect=OSError("lectura fallida"))),
                             terminal=Mock(), voice=Mock())
    visual = Mock()
    panel = SimpleNamespace(main_window=SimpleNamespace(neural=neural, aplicar_config_visual=visual))
    with pytest.raises(RuntimeError, match="seguridad y privacidad"):
        aplicar(panel)
    neural.terminal.actualizar_nivel_seguridad.assert_not_called()
    neural.voice.aplicar_config.assert_not_called()
    visual.assert_not_called()


def panel_ficticio(tmp_path):
    class Campo:
        def text(self): return "valor ficticio"
        currentText = text
        def currentData(self): return "gemini"
        def value(self): return 100
        def isChecked(self): return True
        def toPlainText(self): return ""

    class Panel:
        def __getattr__(self, nombre):
            return Campo()
    panel = Panel()
    panel.current_download_folder = panel._default_download_folder = str(tmp_path)
    panel.current_panel_rgb = "30,30,46"
    panel.current_text_color = panel.current_accent_color = "#ffffff"
    panel.current_screenshot_folder = panel.current_scripts_folder = str(tmp_path)
    panel.config = SimpleNamespace(set_many=Mock())
    panel._snapshot_reinicio = Mock(return_value={})
    panel.accept = Mock()
    return panel


def test_guardar_con_aplicacion_fallida_no_afirma_que_no_hace_falta_reiniciar(tmp_path):
    panel = panel_ficticio(tmp_path)
    panel._aplicar_en_caliente = Mock(side_effect=RuntimeError("No pude aplicar seguridad"))
    mensajes = SimpleNamespace(warning=Mock(), information=Mock())
    guardar = metodos("kalix_settings.py", "SettingsWindow", {"_save_settings"},
        QMessageBox=mensajes, data_path=lambda nombre: str(tmp_path / "entorno_ficticio"),
        os=SimpleNamespace(path=os.path, environ={}), set_key=Mock())["_save_settings"]
    guardar(panel)
    mensajes.warning.assert_called_once()
    assert "Reinicia KALIX" in mensajes.warning.call_args.args[-1]
    mensajes.information.assert_not_called()
    panel._snapshot_reinicio.assert_not_called()
    panel.accept.assert_not_called()


def test_configmanager_conserva_preferencias_de_un_json_con_bom(tmp_path):
    ruta = tmp_path / "config_prueba.json"
    ruta.write_text('{"GUI": {"window_width": 1234}}', encoding="utf-8-sig")

    config = ConfigManager(ruta)

    assert config.get("GUI", "window_width") == 1234
    assert config.set("GUI", "window_height", 789)
    assert json.loads(ruta.read_text(encoding="utf-8"))["GUI"]["window_width"] == 1234
    assert not ruta.with_suffix(".json.corrupto").exists()


def test_configmanager_respalda_y_reemplaza_un_json_con_utf8_invalido(tmp_path):
    ruta = tmp_path / "config_prueba.json"
    original = bytes([255])
    ruta.write_bytes(original)

    config = ConfigManager(ruta)

    assert ruta.with_suffix(".json.corrupto").read_bytes() == original
    assert json.loads(ruta.read_text(encoding="utf-8")) == config.config_data
    assert config.set("GUI", "window_width", 1234)
    assert ConfigManager(ruta).get("GUI", "window_width") == 1234


@pytest.mark.parametrize("metodo", ["save_config", "set", "set_many", "reset_category"])
def test_configmanager_devuelve_falso_y_conserva_json_y_snapshot_si_no_publica(tmp_path, monkeypatch, metodo):
    ruta = tmp_path / "config_prueba.json"
    config = ConfigManager(ruta)
    if metodo == "reset_category":
        assert config.set("System", "security_level", "estricto") is True
    anterior = ruta.read_bytes()
    snapshot = copy.deepcopy(config._snapshot_guardado)
    publicar = Mock(side_effect=OSError("fallo de publicación simulado"))
    monkeypatch.setattr(os, "replace", publicar)
    if metodo == "save_config":
        config.config_data["System"]["security_level"] = "estricto"
        resultado = config.save_config()
    elif metodo == "set":
        resultado = config.set("System", "security_level", "estricto")
    elif metodo == "set_many":
        resultado = config.set_many({"System": {"security_level": "estricto"}})
    else:
        resultado = config.reset_category("System")
    assert resultado is False
    assert ruta.read_bytes() == anterior
    assert config._snapshot_guardado == snapshot
    if metodo != "save_config":
        esperado_memoria = "estricto" if metodo == "reset_category" else "normal"
        assert config.get("System", "security_level") == esperado_memoria
    assert not list(tmp_path.glob("*.tmp"))
    publicar.assert_called_once()


def test_configmanager_get_none_no_reconstruye_defaults(tmp_path, monkeypatch):
    ruta = tmp_path / "config_cache.json"
    config = ConfigManager(ruta)
    contador = Mock(side_effect=config._default_config)
    monkeypatch.setattr(config, "_default_config", contador)

    for _ in range(5):
        assert config.get("Mascota", "posicion") is None
        assert config.get("CategoriaInexistente", "clave") is None

    contador.assert_not_called()


@pytest.mark.parametrize("metodo", ["save_config", "set", "set_many", "reset_category"])
def test_configmanager_devuelve_verdadero_solo_tras_publicar(tmp_path, metodo):
    ruta = tmp_path / "config_prueba.json"
    config = ConfigManager(ruta)
    if metodo == "save_config":
        config.config_data["System"]["security_level"] = "estricto"
        resultado = config.save_config()
    elif metodo == "set":
        resultado = config.set("System", "security_level", "estricto")
    elif metodo == "set_many":
        resultado = config.set_many({"System": {"security_level": "estricto"}})
    else:
        assert config.set("System", "security_level", "estricto") is True
        resultado = config.reset_category("System")
    assert resultado is True
    esperado = "normal" if metodo == "reset_category" else "estricto"
    assert ConfigManager(ruta).get("System", "security_level") == esperado


def test_guardado_fallido_no_aplica_seguridad_ni_env_ni_anuncia_exito(ajustes, tmp_path, monkeypatch):
    neural, editor, _ = ajustes
    ruta = Path(editor.config_file)
    anterior = ruta.read_bytes()
    snapshot = copy.deepcopy(editor._snapshot_guardado)
    panel = panel_ficticio(tmp_path)
    panel.config = editor
    panel.main_window = SimpleNamespace(neural=neural)
    panel.combo_seguridad = SimpleNamespace(currentText=lambda: "estricto")
    panel.check_historial = SimpleNamespace(isChecked=lambda: False)
    aplicar = metodos("kalix_settings.py", "SettingsWindow", {"_aplicar_en_caliente"})["_aplicar_en_caliente"]
    panel._aplicar_en_caliente = Mock(side_effect=lambda: aplicar(panel))
    mensajes = SimpleNamespace(warning=Mock(), information=Mock())
    entorno = tmp_path / "entorno_que_no_debe_crearse"
    escribir_env = Mock()
    guardar = metodos("kalix_settings.py", "SettingsWindow", {"_save_settings"},
        QMessageBox=mensajes, data_path=lambda nombre: str(entorno),
        os=SimpleNamespace(path=os.path, environ={}), set_key=escribir_env)["_save_settings"]
    monkeypatch.setattr(os, "replace", Mock(side_effect=OSError("disco temporal no publicable")))
    guardar(panel)
    assert ruta.read_bytes() == anterior and editor._snapshot_guardado == snapshot
    assert neural.config.get("System", "security_level") == "normal"
    assert neural.config.get("IA", "save_history") is True
    assert neural.terminal.nivel_seguridad == "normal"
    panel._aplicar_en_caliente.assert_not_called()
    escribir_env.assert_not_called()
    assert not entorno.exists()
    mensajes.warning.assert_called_once()
    assert mensajes.warning.call_args.args[1] == "Preferencias no guardadas"
    mensajes.information.assert_not_called()
    panel._snapshot_reinicio.assert_not_called()
    panel.accept.assert_not_called()


@pytest.mark.parametrize("tipo_fallo", ["crear_env", "clave"])
def test_fallo_entorno_no_retrasa_seguridad_y_privacidad_persistidas(ajustes, tmp_path, monkeypatch, tipo_fallo):
    neural, editor, _ = ajustes
    panel = panel_ficticio(tmp_path)
    panel.config = editor
    panel.main_window = SimpleNamespace(neural=neural)
    panel.combo_seguridad = SimpleNamespace(currentText=lambda: "estricto")
    panel.check_historial = SimpleNamespace(isChecked=lambda: False)
    aplicar = metodos("kalix_settings.py", "SettingsWindow", {"_aplicar_en_caliente"})["_aplicar_en_caliente"]
    panel._aplicar_en_caliente = Mock(side_effect=lambda: aplicar(panel))
    mensajes = SimpleNamespace(warning=Mock(), information=Mock())
    entorno = tmp_path / "entorno_ficticio"
    variables = {}
    abrir_real = builtins.open

    def abrir(ruta, modo="r", *args, **kwargs):
        if os.fspath(ruta) == str(entorno):
            raise PermissionError("No se puede crear el entorno ficticio")
        return abrir_real(ruta, modo, *args, **kwargs)

    def escribir_clave(ruta, clave, valor):
        if clave == "OLLAMA_URL":
            raise PermissionError("Clave no publicable")
        return True, clave, valor
    escribir_env = Mock(side_effect=escribir_clave)
    if tipo_fallo == "crear_env":
        monkeypatch.setattr(builtins, "open", abrir)
    else:
        entorno.write_text("entorno ficticio", encoding="utf-8")
    guardar = metodos("kalix_settings.py", "SettingsWindow", {"_save_settings"},
        QMessageBox=mensajes, data_path=lambda nombre: str(entorno),
        os=SimpleNamespace(path=os.path, environ=variables), set_key=escribir_env)["_save_settings"]
    guardar(panel)
    assert neural.config.get("System", "security_level") == "estricto"
    assert neural.config.get("IA", "save_history") is False
    assert neural.terminal.nivel_seguridad == "estricto"
    recargada = ConfigManager(editor.config_file)
    assert recargada.get("System", "security_level") == "estricto"
    assert recargada.get("IA", "save_history") is False
    panel._aplicar_en_caliente.assert_called_once()
    mensajes.warning.assert_called_once()
    assert mensajes.warning.call_args.args[1] == "Claves no guardadas"
    if tipo_fallo == "crear_env":
        escribir_env.assert_not_called()
        assert not entorno.exists() and not variables
    else:
        assert "OLLAMA_URL" in mensajes.warning.call_args.args[-1]
        assert "OLLAMA_URL" not in variables
    mensajes.information.assert_not_called()
    panel._snapshot_reinicio.assert_not_called()
    panel.accept.assert_not_called()


@pytest.mark.parametrize("proveedor,esperado", [
    ("agy_cli", "modelo-agy_cli"),
    ("ollama", "modelo-ollama"),
])
def test_guardado_correcto_conserva_modelo_por_proveedor_y_ofrece_reinicio(ajustes, tmp_path, proveedor, esperado):
    neural, editor, _ = ajustes
    panel = panel_ficticio(tmp_path)
    panel.config = editor
    panel.main_window = SimpleNamespace(neural=neural)
    panel.combo_seguridad = SimpleNamespace(currentText=lambda: "estricto")
    panel.check_historial = SimpleNamespace(isChecked=lambda: False)
    panel.check_respaldo = SimpleNamespace(isChecked=lambda: True)
    panel.combo_proveedor = SimpleNamespace(currentData=lambda: proveedor)
    panel.input_agy_fast_model = SimpleNamespace(text=lambda: "modelo-agy_cli")
    panel.combo_modelo_ollama = SimpleNamespace(currentText=lambda: "modelo-ollama")
    panel._estado_inicial_reinicio = {"provider": "anterior"}
    panel._ofrecer_reinicio = Mock()
    aplicar = metodos("kalix_settings.py", "SettingsWindow", {"_aplicar_en_caliente"})["_aplicar_en_caliente"]
    panel._aplicar_en_caliente = Mock(side_effect=lambda: aplicar(panel))
    escribir_env = Mock(return_value=(True, "clave", "valor ficticio"))
    mensajes = SimpleNamespace(warning=Mock(), information=Mock())
    variables = {}
    entorno = tmp_path / "entorno_ficticio"
    guardar = metodos("kalix_settings.py", "SettingsWindow", {"_save_settings"},
        QMessageBox=mensajes, data_path=lambda nombre: str(entorno),
        os=SimpleNamespace(path=os.path, environ=variables), set_key=escribir_env)["_save_settings"]
    guardar(panel)
    assert neural.config.get("System", "security_level") == "estricto"
    assert neural.config.get("IA", "save_history") is False
    assert neural.config.get("IA", "provider") == proveedor
    assert variables["DEFAULT_PROVIDER"] == proveedor
    assert variables["DEFAULT_MODEL"] == esperado
    assert any(llamada.args[1:] == ("DEFAULT_MODEL", esperado)
               for llamada in escribir_env.call_args_list)
    panel._ofrecer_reinicio.assert_called_once()
    mensajes.warning.assert_not_called()
    panel.accept.assert_not_called()
