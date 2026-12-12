"""Regresiones funcionales de acciones P2, con archivos temporales y hardware ficticio."""
import ast
import json
import os
import queue
import re
import shutil
import subprocess
import sys
import threading
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

RAIZ = Path(__file__).resolve().parent.parent


def clase_real(archivo, nombre, **entorno):
    arbol = ast.parse((RAIZ / archivo).read_text(encoding="utf-8-sig"))
    nodo = next(n for n in arbol.body if isinstance(n, ast.ClassDef) and n.name == nombre)
    exec(compile(ast.Module(body=[nodo], type_ignores=[]), archivo, "exec"), entorno)
    return entorno[nombre]


@pytest.fixture
def dev(tmp_path):
    env = dict(ast=ast, os=os, re=re, shutil=shutil, sys=sys, subprocess=subprocess,
               datetime=datetime, data_path=lambda n: str(tmp_path / n),
               project_root=lambda: tmp_path)
    clase = clase_real("dev_agent.py", "DevAgent", **env)
    agente = clase(scripts_dir=str(tmp_path / "scripts"),
                   backups_dir=str(tmp_path / "backups"))
    return agente, env, tmp_path


@pytest.mark.parametrize("codigo", ["return 1", "break", "continue"])
def test_codigo_fuera_de_contexto_no_sobrescribe_original(dev, codigo):
    agente, _, _ = dev
    ruta = Path(agente.scripts_dir) / "original.py"
    ruta.write_text("x = 1\n", encoding="utf-8")
    assert not agente.self_edit("original.py", codigo)[0]
    assert ruta.read_text(encoding="utf-8") == "x = 1\n"
    assert not list(Path(agente.backups_dir).iterdir())


@pytest.mark.parametrize("fallo_escritura", [True, False])
def test_rollback_fallido_no_afirma_haber_restaurado(dev, monkeypatch, fallo_escritura):
    agente, _, _ = dev
    ruta = Path(agente.scripts_dir) / "original.py"
    ruta.write_text("x=1", encoding="utf-8")
    agente._restaurar_desde = Mock(return_value=False)
    if fallo_escritura:
        import builtins
        abrir = builtins.open

        def escribir_fallido(archivo, modo="r", *args, **kwargs):
            if os.fspath(archivo) == str(ruta) and modo == "w":
                raise OSError("fallo de escritura simulado")
            return abrir(archivo, modo, *args, **kwargs)
        monkeypatch.setattr(builtins, "open", escribir_fallido)
    else:
        agente.validar_sintaxis = Mock(side_effect=[(True, "ok"), (False, "corrupción simulada")])
    ok, mensaje = agente.self_edit("original.py", "x=2")
    assert not ok
    assert "manualmente" in mensaje
    assert "Restauré" not in mensaje and "Ya restauré" not in mensaje
    assert "no se perdió nada" not in mensaje
    agente._restaurar_desde.assert_called_once()


def test_backups_mismo_segundo_orden_poda_y_restauracion_antigua(dev):
    agente, env, _ = dev
    # Se sustituye el reloj del código real, no se necesitan sleeps.
    agente.crear_backup.__func__.__globals__["datetime"] = SimpleNamespace(
        now=lambda: SimpleNamespace(strftime=lambda formato: "20261001_120000"))
    ruta = Path(agente.scripts_dir) / "datos.py"
    for i in range(14):
        ruta.write_text(f"x={i}", encoding="utf-8")
        copia = agente.crear_backup(str(ruta))
        assert copia and Path(copia).is_file()
    copias = agente.listar_backups("datos.py")
    assert len(copias) == 10
    assert copias[0].endswith("_13.bak")
    assert copias[-1].endswith("_4.bak")
    ruta.write_text("x=999", encoding="utf-8")
    assert agente.restaurar_backup("datos.py", 9)[0]
    assert ruta.read_text(encoding="utf-8") == "x=4"
    assert len(agente.listar_backups("datos.py")) == 10
    assert (Path(agente.backups_dir) / agente.listar_backups("datos.py")[0]).read_text(
        encoding="utf-8") == "x=999"


def test_restauracion_aborta_si_falla_backup_del_estado_actual(dev):
    agente, _, _ = dev
    ruta = Path(agente.scripts_dir) / "datos.py"
    ruta.write_text("x=1", encoding="utf-8")
    agente.crear_backup(str(ruta))
    ruta.write_text("x=2", encoding="utf-8")
    agente.crear_backup = Mock(return_value=None)
    agente._restaurar_desde = Mock()
    assert not agente.restaurar_backup("datos.py")[0]
    assert ruta.read_text(encoding="utf-8") == "x=2"
    agente._restaurar_desde.assert_not_called()


@pytest.mark.parametrize("nombre", ["../fuera.py", "../scripts_otra/fuera.py"])
def test_save_script_no_sale_de_carpeta(dev, nombre):
    agente, _, temporal = dev
    fuera = temporal / "fuera.py"
    fuera.write_text("x=1", encoding="utf-8")
    assert agente.save_script("x=2", nombre).startswith("Error_Ruta:")
    assert fuera.read_text(encoding="utf-8") == "x=1"


def test_save_script_rechaza_ruta_absoluta_y_enlace_fuera(dev):
    agente, _, temporal = dev
    fuera = temporal / "fuera.py"
    fuera.write_text("x=1", encoding="utf-8")
    assert agente.save_script("x=2", str(fuera)).startswith("Error_Ruta:")
    enlace = Path(agente.scripts_dir) / "enlace.py"
    try:
        enlace.symlink_to(fuera)
    except OSError:
        pytest.skip("El sistema no permite enlaces simbólicos en este entorno")
    assert agente.save_script("x=2", "enlace.py").startswith("Error_Ruta:")
    assert fuera.read_text(encoding="utf-8") == "x=1"


def test_dev_actualizar_config_conserva_estado_si_ajuste_invalido(dev):
    agente, _, temporal = dev
    anterior = (agente.scripts_dir, agente.timeout)
    with pytest.raises(ValueError):
        agente.actualizar_config("nuevos", 0)
    assert (agente.scripts_dir, agente.timeout) == anterior
    agente.actualizar_config("nuevos", 21)
    assert agente.scripts_dir == str(temporal / "nuevos")
    assert agente.timeout == 21 and Path(agente.scripts_dir).is_dir()


def test_frozen_valida_python_externo_sin_lanzar_app(dev, monkeypatch):
    agente, _, temporal = dev
    ejecutable = temporal / "KALIX.exe"
    ejecutable.write_bytes(b"")
    externo = temporal / "python.exe"
    externo.write_bytes(b"")
    globales = agente.execute_script.__func__.__globals__
    globales["sys"] = SimpleNamespace(frozen=True, executable=str(ejecutable))
    llamadas = []

    def proceso(comando, **kwargs):
        llamadas.append((comando, kwargs))
        assert comando[0] != str(ejecutable)
        return SimpleNamespace(returncode=0, stdout="3\n" if "-c" in comando else "resultado", stderr="")
    globales["subprocess"] = SimpleNamespace(run=proceso,
        TimeoutExpired=subprocess.TimeoutExpired, CREATE_NO_WINDOW=0)
    agente.python_executable = str(externo)
    script = Path(agente.scripts_dir) / "prueba.py"
    script.write_text("print('resultado')", encoding="utf-8")
    assert agente.execute_script(str(script)) == (True, "resultado")
    assert llamadas[0][0][-2:] == ["-c", "import sys; print(sys.version_info.major)"]
    assert llamadas[-1][0] == [str(externo), str(script)]
    assert llamadas[-1][1]["cwd"] == str(script.parent)


def test_frozen_sin_interprete_no_ejecuta_kalix(dev, monkeypatch):
    agente, _, temporal = dev
    globales = agente.execute_script.__func__.__globals__
    globales["sys"] = SimpleNamespace(frozen=True, executable=str(temporal / "KALIX.exe"))
    monkeypatch.delenv("KALIX_PYTHON", raising=False)
    monkeypatch.setattr(shutil, "which", lambda nombre: None)
    ejecutar = Mock()
    globales["subprocess"] = SimpleNamespace(run=ejecutar, TimeoutExpired=subprocess.TimeoutExpired)
    ok, mensaje = agente.execute_script(str(temporal / "script.py"))
    assert not ok and "Python 3 externo" in mensaje
    ejecutar.assert_not_called()


@pytest.mark.parametrize("lanzador", [True, False])
def test_frozen_descubre_python_path_tras_candidato_invalido(dev, monkeypatch, lanzador):
    agente, _, temporal = dev
    globales = agente.execute_script.__func__.__globals__
    app = temporal / "KALIX.exe"
    app.write_bytes(b"")
    globales["sys"] = SimpleNamespace(frozen=True, executable=str(app))
    # Un Python local antiguo no debe impedir descubrir el Python 3 de PATH.
    local = temporal / "python" / "python.exe"
    local.parent.mkdir()
    local.write_bytes(b"")
    externo = temporal / ("py.exe" if lanzador else "python_externo.exe")
    externo.write_bytes(b"")
    agente.python_executable = str(app)  # Se filtra: nunca se ejecuta Kalix.
    monkeypatch.setattr(shutil, "which", lambda nombre:
        str(externo) if nombre == ("py" if lanzador else "python") else None)
    ejecutados = []

    def run_ficticio(comando, **opciones):
        ejecutados.append(comando)
        assert comando[0] != str(app)
        return SimpleNamespace(returncode=0, stdout="2" if comando[0] == str(local) else "3")
    globales["subprocess"] = SimpleNamespace(run=run_ficticio,
        TimeoutExpired=subprocess.TimeoutExpired, CREATE_NO_WINDOW=0)
    esperado = [str(externo), "-3"] if lanzador else [str(externo)]
    assert agente._python_para_scripts() == esperado
    assert len(ejecutados) == 2
    assert ejecutados[-1] == esperado + ["-c", "import sys; print(sys.version_info.major)"]


@pytest.fixture
def lector(tmp_path):
    clase = clase_real("file_reader.py", "FileReader", os=os)
    lector = clase.__new__(clase)
    lector.search_dirs = [str(tmp_path / "primera"), str(tmp_path / "segunda")]
    for carpeta in lector.search_dirs:
        Path(carpeta).mkdir()
    return lector


def test_busqueda_prioriza_exacta_global_y_rechaza_ambiguedad(lector):
    a, b = map(Path, lector.search_dirs)
    (a / "viejo informe.txt").write_text("viejo", encoding="utf-8")
    exacto = b / "informe.txt"
    exacto.write_text("correcto", encoding="utf-8")
    assert lector.find_file("informe.txt") == str(exacto)
    (a / "informe.txt").write_text("otro", encoding="utf-8")
    assert lector.find_file("informe.txt") is None
    assert "varios archivos" in lector.ultimo_error
    assert lector.find_file(str(exacto)) == str(exacto)
    assert lector.ultimo_error == ""


def test_carpeta_desconocida_no_crea_ni_mueve_archivos(tmp_path, monkeypatch):
    clase = clase_real("file_controller.py", "FileController", os=os)
    controlador = clase.__new__(clase)
    origen = tmp_path / "origen.txt"
    origen.write_text("original", encoding="utf-8")
    controlador.buscador = SimpleNamespace(find_file=lambda consulta: str(origen))
    crear = Mock()
    mover = Mock()
    monkeypatch.setattr(os, "makedirs", crear)
    monkeypatch.setattr(os, "replace", mover)
    assert "No reconocí" in controlador.crear_archivo("nuevo.txt", carpeta="videos")
    assert "No reconocí" in controlador.mover_archivo("origen", "videos")
    crear.assert_not_called()
    mover.assert_not_called()
    assert origen.read_text(encoding="utf-8") == "original"


class EntradaFicticia:
    def __init__(self):
        self.abiertas = set()
        self.fallar_release = False
        self.position = (0, 0)

    def press(self, tecla):
        self.abiertas.add(tecla)

    def release(self, tecla):
        if self.fallar_release:
            self.fallar_release = False
            raise OSError("liberación fallida una vez")
        self.abiertas.discard(tecla)


@pytest.fixture
def motor():
    clase = clase_real("macro_engine.py", "MacroEngine", queue=queue, threading=threading,
        time=SimpleNamespace(monotonic=lambda: 10.0, sleep=lambda retraso: None),
        json=json, KeyboardController=EntradaFicticia, MouseController=EntradaFicticia,
        KalixDatabase=lambda: None, Button=SimpleNamespace(left="left", right="right"))
    motor = clase()
    motor._string_a_tecla = lambda tecla: tecla
    return motor


def test_captura_reordena_timestamps_y_cierra_admision(motor):
    motor.grabando = True
    motor.tiempo_inicio = 10.0
    motor._eventos_queue.put(dict(tipo="teclado_release", tecla="ctrl", _timestamp=10.2))
    motor._eventos_queue.put(dict(tipo="teclado_press", tecla="ctrl", _timestamp=10.1))
    eventos = motor.detener_escucha()
    assert [e["tipo"] for e in eventos] == ["teclado_press", "teclado_release"]
    assert all(e["retraso"] >= 0 for e in eventos)
    motor._registrar_evento(dict(tipo="teclado_press", tecla="a"))
    assert motor._eventos_queue.empty()
    assert motor._reproducir(eventos)
    assert not motor.teclado.abiertas


def test_reproduccion_libera_teclas_y_botones_incompletos(motor):
    eventos = [dict(tipo="teclado_press", tecla="shift", retraso=0),
               dict(tipo="raton_click", boton="left", pressed=True, x=1, y=2, retraso=0)]
    assert motor._reproducir(eventos)
    assert not motor.teclado.abiertas and not motor.raton.abiertas


def test_reproduccion_reintenta_release_fallido_y_reporta_error(motor):
    motor.teclado.fallar_release = True
    eventos = [dict(tipo="teclado_press", tecla="ctrl", retraso=0),
               dict(tipo="teclado_release", tecla="ctrl", retraso=0)]
    assert not motor._reproducir(eventos)
    assert not motor.teclado.abiertas


def test_macro_sincrona_informa_fallo_real(motor):
    motor.db = SimpleNamespace(cargar_macro=lambda nombre: [json.dumps([
        dict(tipo="teclado_press", tecla="ctrl", retraso="incorrecto")])])
    ok, mensaje = motor.ejecutar_macro("prueba", esperar=True)
    assert not ok and "fallidos" in mensaje


def test_piloto_no_reinicia_antes_de_terminar_hilo_anterior():
    clase = clase_real("autopilot_engine.py", "AutopilotEngine", json=json,
        threading=threading, time=SimpleNamespace(sleep=lambda pausa: None))
    iniciado, liberar = threading.Event(), threading.Event()
    llamadas = []

    def reproducir(eventos, cancelacion=None):
        llamadas.append(eventos)
        iniciado.set()
        assert liberar.wait(2)
        return True
    motor = SimpleNamespace(db=SimpleNamespace(cargar_macro=lambda nombre: ["[]"]),
                            _reproducir=reproducir)
    piloto = clase(motor)
    try:
        assert piloto.iniciar("vieja", 2)[0]
        assert iniciado.wait(1)
        piloto.detener()
        ok, mensaje = piloto.iniciar("nueva", 1)
        assert not ok and "todavía está terminando" in mensaje
        assert piloto.macro_actual == "vieja"
    finally:
        liberar.set()
        if piloto._hilo:
            piloto._hilo.join(2)
    assert len(llamadas) == 1
    assert piloto.iniciar("nueva", 1)[0]
    piloto._hilo.join(2)
    assert piloto.macro_actual == "nueva" and piloto.ciclos_completados == 1


@pytest.mark.parametrize("lado_fallido", ["izquierda", "derecha"])
def test_dividir_pantalla_propagando_fallos_reales(lado_fallido):
    clase = clase_real("native_ui.py", "NativeUI", _WIN32_DISPONIBLE=True,
        win32gui=SimpleNamespace(GetSystemMetrics=lambda dato: 1000),
        win32con=SimpleNamespace(SM_CXSCREEN=0, SM_CYSCREEN=1))
    controlador = clase()
    controlador.mover_ventana = lambda nombre, *a: (
        "No pude mover esa ventana: fallo simulado" if nombre == lado_fallido
        else f"Ventana '{nombre}' movida.")
    assert controlador.dividir_pantalla("izquierda", "derecha").startswith("No pude mover")


@pytest.fixture
def sistema(monkeypatch):
    teclado = SimpleNamespace(hotkey=Mock(), press=Mock(), write=Mock())
    clase = clase_real("system_controller.py", "SystemController", os=os, re=re,
        pyautogui=teclado, time=SimpleNamespace(sleep=lambda pausa: None))
    controlador = clase()
    controlador._navegador = dict(nombre="Brave", proceso="brave", ventana="brave", ruta=None)
    return controlador, teclado


@pytest.mark.parametrize("spotify", [False, True])
def test_dictado_y_spotify_escriben_unicode_integro(sistema, monkeypatch, spotify):
    controlador, teclado_ascii = sistema
    literal = "niñez, canción de María: ¡sí!\nárbol 🐈"
    escrito = []
    monkeypatch.setitem(sys.modules, "pynput.keyboard", SimpleNamespace(
        Controller=lambda: SimpleNamespace(type=escrito.append)))
    monkeypatch.setattr(os, "startfile", Mock())
    controlador._buscar_en_menu_inicio = Mock(return_value="spotify.lnk")
    controlador._esperar_ventana = Mock(return_value=True)
    respuesta = controlador.reproducir_en_spotify(literal) if spotify else controlador.escribir_texto(literal)
    assert not respuesta.startswith("Error")
    assert escrito == [literal]
    teclado_ascii.write.assert_not_called()


@pytest.mark.parametrize("accion", ["apagar_pc", "reiniciar_pc", "cerrar_sesion"])
@pytest.mark.parametrize("codigo, detalle", [(1, "Acceso denegado"), (5, "")])
def test_energia_informa_error_de_windows_y_conserva_exito(sistema, accion, codigo, detalle):
    controlador, _ = sistema
    controlador._run_oculto = Mock(return_value=SimpleNamespace(returncode=codigo, stderr=detalle))
    respuesta = getattr(controlador, accion)()
    assert respuesta.startswith("No pude")
    assert (detalle or str(codigo)) in respuesta
    controlador._run_oculto.return_value = SimpleNamespace(returncode=0, stderr="")
    assert not getattr(controlador, accion)().startswith("No pude")


def test_suspender_pc_usa_powrprof_sin_hibernar_e_informa_errores(sistema, monkeypatch):
    import ctypes
    controlador, _ = sistema
    llamadas = []

    def fake_suspend(hibernate, force, disable_wake):
        llamadas.append((hibernate, force, disable_wake))
        return True

    fake_windll = SimpleNamespace(
        powrprof=SimpleNamespace(SetSuspendState=fake_suspend),
        kernel32=SimpleNamespace(GetLastError=lambda: 5),
    )
    monkeypatch.setattr(ctypes, "windll", fake_windll, raising=False)
    assert controlador.suspender_pc() == "Suspendiendo el equipo."
    assert llamadas == [(False, False, False)]

    fake_windll.powrprof.SetSuspendState = lambda h, f, d: False
    monkeypatch.setattr(ctypes, "GetLastError", lambda: 0)
    resp_err = controlador.suspender_pc()
    assert resp_err.startswith("No pude suspender") and "5" in resp_err


def test_system_controller_cerrar_menu_inicio_papelera_y_enum_windows(sistema, monkeypatch):
    import ctypes
    controlador, _ = sistema
    controlador._run_oculto = Mock(return_value=SimpleNamespace(returncode=0))

    # Bloquea comodines y elimina doble .exe
    assert "comodines" in controlador.cerrar_programa("*")
    assert "comodines" in controlador.cerrar_programa("chrome*")
    assert "comodines" in controlador.cerrar_programa("app?")
    controlador._run_oculto.assert_not_called()

    controlador.cerrar_programa("chrome.exe")
    assert controlador._run_oculto.call_args.args[0] == ["taskkill", "/F", "/IM", "chrome.exe", "/T"]
    controlador.cerrar_programa("notepad.exe")
    assert controlador._run_oculto.call_args.args[0] == ["taskkill", "/IM", "notepad.exe"]

    # APPDATA / PROGRAMDATA nulos no crashean _buscar_en_menu_inicio
    monkeypatch.delenv("APPDATA", raising=False)
    monkeypatch.delenv("PROGRAMDATA", raising=False)
    assert controlador._buscar_en_menu_inicio("spotify") is None

    # vaciar_papelera diferencia vacía vs acceso denegado vs error genérico
    shell32 = SimpleNamespace(SHEmptyRecycleBinW=Mock(return_value=-2147418113))  # 0x8000FFFF
    monkeypatch.setattr(ctypes, "windll", SimpleNamespace(shell32=shell32), raising=False)
    assert "ya estaba vacía" in controlador.vaciar_papelera()
    shell32.SHEmptyRecycleBinW.return_value = -2147024891  # 0x80070005 E_ACCESSDENIED
    assert "acceso denegado" in controlador.vaciar_papelera()
    shell32.SHEmptyRecycleBinW.return_value = -2147467259  # 0x80004005 E_FAIL
    assert "0x80004005" in controlador.vaciar_papelera()
    shell32.SHEmptyRecycleBinW.return_value = 0
    assert "vaciada" in controlador.vaciar_papelera()

    # _traer_ventana_proceso_al_frente no devuelve False en EnumWindows (evita pywintypes.error)
    enfocadas = []

    def enum_windows_strict(cb, param):
        for hwnd in (101, 202):
            if cb(hwnd, param) is False:
                raise RuntimeError("pywintypes.error simulado por return False")

    monkeypatch.setitem(sys.modules, "psutil", SimpleNamespace(
        Process=lambda pid: SimpleNamespace(name=lambda: "Spotify.exe" if pid == 10 else "other.exe")))
    monkeypatch.setitem(sys.modules, "win32con", SimpleNamespace(SW_RESTORE=9))
    monkeypatch.setitem(sys.modules, "win32process", SimpleNamespace(
        GetWindowThreadProcessId=lambda hwnd: (1, 10 if hwnd == 101 else 20)))
    monkeypatch.setitem(sys.modules, "win32gui", SimpleNamespace(
        EnumWindows=enum_windows_strict,
        IsWindowVisible=lambda hwnd: True,
        GetWindowText=lambda hwnd: "Spotify Premium" if hwnd == 101 else "Otra",
        IsIconic=lambda hwnd: False,
        ShowWindow=Mock(),
        SetForegroundWindow=enfocadas.append,
    ))
    assert controlador._traer_ventana_proceso_al_frente("spotify.exe") is True
    assert enfocadas == [101]


@pytest.mark.parametrize("nombre, busqueda, proceso", [
    ("navegador firefox", "firefox", "firefox"),
    ("Browser Google Chrome", "chrome", "chrome"),
    ("navegador Microsoft Edge", "edge", "msedge"),
])
def test_navegador_explicito_abre_y_cierra_el_pedido(sistema, monkeypatch, nombre, busqueda, proceso):
    controlador, _ = sistema
    abrir = Mock()
    monkeypatch.setattr(os, "startfile", abrir)
    controlador._buscar_en_menu_inicio = Mock(return_value=f"{busqueda}.lnk")
    controlador.abrir_navegador = Mock(return_value="Predeterminado")
    controlador.abrir_programa(nombre)
    controlador._buscar_en_menu_inicio.assert_called_once_with(busqueda)
    abrir.assert_called_once_with(f"{busqueda}.lnk")
    controlador.abrir_navegador.assert_not_called()
    controlador._run_oculto = Mock(return_value=SimpleNamespace(returncode=0))
    controlador.cerrar_programa(nombre)
    assert controlador._run_oculto.call_args.args[0] == ["taskkill", "/F", "/IM", f"{proceso}.exe", "/T"]
    assert "brave" not in controlador.resolver_alias_navegador(nombre).lower()


def test_navegador_generico_conserva_predeterminado(sistema):
    controlador, _ = sistema
    controlador.abrir_navegador = Mock(return_value="Predeterminado")
    assert controlador.abrir_programa("navegador") == "Predeterminado"
    controlador._run_oculto = Mock(return_value=SimpleNamespace(returncode=0))
    controlador.cerrar_programa("browser")
    assert "brave.exe" in controlador._run_oculto.call_args.args[0]


@pytest.mark.parametrize("audio", [False, True])
def test_descargas_con_titulo_igual_reservan_rutas_distintas(tmp_path, audio):
    clase = clase_real("media_downloader.py", "MediaDownloader", os=os,
                      _LoggerSilencioso=lambda: None)
    descargador = clase(carpeta_descargas=str(tmp_path))
    destinos = []

    def descarga_ficticia(url, opciones, tipo):
        # Emula el comportamiento del downloader: no volver a escribir un
        # destino que ya existe, para detectar la colisión original.
        datos = dict(title="Mismo título", id=url.rsplit("/", 1)[-1], ext="mp3" if audio else "mp4")
        destino = Path(opciones["outtmpl"] % datos)
        if not destino.exists():
            destino.write_text(datos["id"], encoding="utf-8")
        destinos.append(destino)
        return str(destino)
    descargador._ejecutar_descarga = descarga_ficticia
    metodo = descargador.descargar_audio if audio else descargador.descargar_video
    metodo("https://ejemplo.invalid/uno")
    metodo("https://ejemplo.invalid/dos")
    assert destinos[0] != destinos[1]
    assert [p.read_text(encoding="utf-8") for p in destinos] == ["uno", "dos"]


def test_radar_decodifica_tabla_arp_oem_espanola():
    salida = "  192.168.1.25   aa-bb-cc-dd-ee-ff   dinámico\r\n".encode("oem")

    def run_ficticio(comando, **opciones):
        return SimpleNamespace(stdout=salida.decode(opciones["encoding"], errors=opciones["errors"]))
    clase = clase_real("kalix_scan_ip.py", "NetworkScanner", QThread=object,
        pyqtSignal=lambda tipo: None,
        subprocess=SimpleNamespace(run=run_ficticio, CREATE_NO_WINDOW=0))
    assert clase().scan_network() == [dict(ip="192.168.1.25", mac="aa-bb-cc-dd-ee-ff")]


class DispositivoRGBFicticio:
    def __init__(self, nombre, modos, falla=False, conserva_modo=False):
        self.name, self.modes, self.active_mode = nombre, modos, 0
        self.falla, self.conserva_modo = falla, conserva_modo
        self.escritos = []

    def set_mode(self, nombre):
        if self.falla:
            raise OSError("falló cambio de modo")
        if not self.conserva_modo:
            self.active_mode = next(i for i, m in enumerate(self.modes) if m.name == nombre)

    def set_color(self, color):
        # Igual que OpenRGB, los modos NONE/RANDOM no escriben un color.
        if self.modes[self.active_mode].color_mode in (1, 2):
            self.escritos.append(color)


@pytest.mark.parametrize("apagar", [False, True])
def test_rgb_selecciona_modo_compatible_y_no_afirma_exito_parcial(monkeypatch, apagar):
    modo = lambda nombre, colores: SimpleNamespace(name=nombre, color_mode=colores)
    compatible = DispositivoRGBFicticio("RAM", [modo("Rainbow", 0), modo("Static", 2)])
    no_color = DispositivoRGBFicticio("Ventilador", [modo("Rainbow", 3)])
    fallo = DispositivoRGBFicticio("Teclado", [modo("Direct", 1)], falla=True)
    no_actualiza = DispositivoRGBFicticio("Placa", [modo("Rainbow", 0), modo("Direct", 1)], conserva_modo=True)
    dispositivos = [compatible, no_color, fallo, no_actualiza]
    cliente = SimpleNamespace(devices=dispositivos, disconnect=Mock())
    monkeypatch.setitem(sys.modules, "openrgb.utils", SimpleNamespace(
        RGBColor=lambda *rgb: rgb, ModeColors=SimpleNamespace(PER_LED=1, MODE_SPECIFIC=2)))
    clase = clase_real("rgb_controller.py", "RGBController", os=os)
    controlador = clase(host="ficticio", port=1)
    controlador._conectar = lambda: cliente
    respuesta = controlador.apagar() if apagar else controlador.set_color("rojo")
    assert compatible.escritos == [(0, 0, 0) if apagar else (255, 0, 0)]
    assert not no_color.escritos and not fallo.escritos and not no_actualiza.escritos
    assert "Ajusté 1" in respuesta and all(d.name in respuesta for d in dispositivos[1:])
    assert "RGB apagada" not in respuesta and "RGB ajustada a color" not in respuesta
    cliente.disconnect.assert_called_once()
    cliente.devices = [compatible]
    respuesta = controlador.apagar() if apagar else controlador.set_color("rojo")
    assert respuesta == ("Iluminación RGB apagada." if apagar else "Iluminación RGB ajustada a color rojo.")


def test_dev_resolver_ruta_impide_traversal_en_lectura_y_edicion(dev):
    agente, _, temporal = dev
    fuera = temporal.parent / "secreto_externo.py"
    with pytest.raises(ValueError):
        agente._resolver_ruta("../secreto_externo.py")
    with pytest.raises(ValueError):
        agente._resolver_ruta(str(fuera))
    assert agente.read_script("../secreto_externo.py").startswith("Error_Ruta:")
    assert agente.self_edit("../secreto_externo.py", "x = 1")[0] is False
    assert agente.analizar_archivo("../secreto_externo.py").startswith("Error_Ruta:")


def test_radar_wifi_desconectado_timeout_y_auditor_sin_doble_escaneo(monkeypatch):
    import kalix_scan_ip
    llamadas_sub = []

    def run_desconectado(comando, **opciones):
        llamadas_sub.append((comando, opciones.get("timeout")))
        return SimpleNamespace(stdout="Nombre : Wi-Fi\nEstado : desconectado\nSSID : MiRedVieja\n")

    monkeypatch.setattr(kalix_scan_ip.subprocess, "run", run_desconectado)
    scanner = kalix_scan_ip.NetworkScanner()
    assert scanner.get_connection_info() == "Ethernet (Cable)"
    assert llamadas_sub[0][1] == 5

    monkeypatch.setattr(
        kalix_scan_ip.subprocess, "run",
        lambda cmd, **kw: SimpleNamespace(stdout="Name : Wi-Fi\nState : connected\nSSID : Casa5G\n"),
    )
    assert scanner.get_connection_info() == "Wi-Fi: Casa5G"

    auditor = kalix_scan_ip.SecurityAuditor()
    escaneos = []
    auditor.escanear_puertos = lambda host="127.0.0.1", puertos=None: (escaneos.append(host) or [80])
    rep, res = auditor.auditar_y_formatear("127.0.0.1")
    assert len(escaneos) == 1
    assert "Puerto 80" in rep and "1 puertos abiertos" in res


def test_rgb_y_retroarch_puertos_vacios_y_udp_sin_bloqueo(monkeypatch):
    import rgb_controller
    import retroarch_controller
    monkeypatch.setenv("OPENRGB_PORT", "")
    monkeypatch.setenv("OPENRGB_HOST", " ")
    rgb = rgb_controller.RGBController()
    assert rgb.host == "127.0.0.1" and rgb.port == 6742

    monkeypatch.setenv("RETROARCH_PORT", "invalido")
    monkeypatch.setenv("RETROARCH_HOST", "")
    ra = retroarch_controller.RetroArchController()
    assert ra.host == "127.0.0.1" and ra.port == 55355

    recibio = []
    enviados = []

    class FakeSock:
        def __enter__(self): return self
        def __exit__(self, *a): pass
        def settimeout(self, t): pass
        def sendto(self, data, addr): enviados.append((data, addr))
        def recvfrom(self, n):
            recibio.append(n)
            return b"PLAYING", ("127.0.0.1", 55355)

    monkeypatch.setattr(retroarch_controller.socket, "socket", lambda *a, **kw: FakeSock())
    assert "Pausa" in ra.pausar()
    assert enviados == [(b"PAUSE_TOGGLE", ("127.0.0.1", 55355))]
    assert recibio == []
    assert ra.obtener_estado() == "PLAYING"
    assert len(recibio) == 1


def test_macro_dpi_y_limpieza_listeners_y_piloto_validacion(motor):
    # DPI scaling en _es_clic_en_hud (150% -> lógico 100..200 equivale a físico 150..300)
    geo = SimpleNamespace(x=lambda: 100, y=lambda: 100, width=lambda: 100, height=lambda: 100)
    motor.overlay_ref = SimpleNamespace(frameGeometry=lambda: geo, devicePixelRatioF=lambda: 1.5)
    assert motor._es_clic_en_hud(250, 250) is True
    assert motor._es_clic_en_hud(110, 110) is False

    # detener_escucha detiene el segundo listener aunque el primero falle
    l1 = SimpleNamespace(stop=Mock(side_effect=OSError("fallo teclado")))
    l2 = SimpleNamespace(stop=Mock())
    motor.teclado_listener = l1
    motor.raton_listener = l2
    motor.detener_escucha()
    l1.stop.assert_called_once()
    l2.stop.assert_called_once()
    assert motor.teclado_listener is None and motor.raton_listener is None

    # AutopilotEngine rechaza repeticiones <= 0 y JSON inválido
    clase = clase_real("autopilot_engine.py", "AutopilotEngine", json=json,
                       threading=threading, time=SimpleNamespace(sleep=lambda s: None))
    motor_malo = SimpleNamespace(db=SimpleNamespace(cargar_macro=lambda n: ["{no es lista}"]))
    piloto = clase(motor_malo, tope_seguridad=5)
    assert piloto.iniciar("rota", repeticiones=2)[0] is False
    motor_ok = SimpleNamespace(db=SimpleNamespace(cargar_macro=lambda n: ["[]"]))
    piloto_ok = clase(motor_ok, tope_seguridad=5)
    assert piloto_ok.iniciar("ok", repeticiones=0)[0] is False
    assert piloto_ok.iniciar("ok", repeticiones=-3)[0] is False
