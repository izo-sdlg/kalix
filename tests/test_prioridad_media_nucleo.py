"""Regresiones del núcleo P2 mediante AST, sin UI, hardware ni motores pesados."""
import ast
import contextlib
from dataclasses import dataclass, field
from datetime import datetime
import json
import os
from pathlib import Path
import queue
import re
import subprocess
import sys
import threading
import time
from types import ModuleType, SimpleNamespace
from unittest.mock import Mock

import pytest

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

from kalix_intenciones import Intencion, Registro, coincide_por_raices, normalizar  # noqa: E402
from kalix_lectura import es_error_archivo, es_error_visual  # noqa: E402


def cargar_ast(nombre, **extras):
    """Carga funciones/clases reales sin ejecutar sus imports o constructores."""
    fuente = RAIZ / (nombre + ".py")
    arbol = ast.parse(fuente.read_text(encoding="utf-8-sig"))
    arbol.body = [n for n in arbol.body if isinstance(
        n, (ast.ClassDef, ast.FunctionDef, ast.Assign))]
    modulo = ModuleType("regresion_" + nombre)
    modulo.__dict__.update(dict(
        contextlib=contextlib, dataclass=dataclass, field=field, datetime=datetime,
        os=os, re=re, json=json, queue=queue, threading=threading, time=time,
        QThread=object, QMainWindow=object, pyqtSignal=lambda *args: None,
        Intencion=Intencion, Registro=Registro, coincide_por_raices=coincide_por_raices,
        normalizar_intencion=normalizar, es_error_archivo=es_error_archivo,
        es_error_visual=es_error_visual, SinConexion=type("SinConexion", (Exception,), {}),
        SinCredenciales=type("SinCredenciales", (Exception,), {}),
        LimiteExcedido=type("LimiteExcedido", (Exception,), {})))
    modulo.__dict__.update(extras)
    sys.modules[modulo.__name__] = modulo
    exec(compile(arbol, str(fuente), "exec"), modulo.__dict__)
    return modulo


@pytest.fixture
def modulo():
    return cargar_ast("kalix_neural")


@pytest.fixture
def nucleo(modulo):
    n = object.__new__(modulo.NeuralThread)
    n._cola = queue.Queue()
    n._turno = 0
    n._pensando_turno = None
    n._comando_en_curso = None
    n._comandos_creados = 0
    n.running = True
    n.modo_silencio = False
    n.voice = Mock(is_speaking=False)
    n.config = SimpleNamespace(get=lambda categoria, clave: {
        ("Voice", "wake_word"): "kalix", ("IA", "provider"): "agy_cli",
        ("IA", "auto_fallback"): True, ("IA", "save_history"): False,
    }.get((categoria, clave)))
    for señal in ("terminal_signal", "comando_signal", "tarea_resultado_signal",
                  "widget_signal", "progress_signal"):
        setattr(n, señal, Mock())
    n._responder = Mock()
    n._chat_con_ia = Mock(return_value=True)
    n.brain = Mock()
    n.manos = Mock()
    n.ui_nativa = Mock()
    n.file_controller = Mock()
    n.file_reader = Mock()
    n.estudiante = Mock(activo=False)
    n.simplificador = Mock(activa=False)
    n.terminal = Mock()
    n.iot = Mock()
    n.motor_macros = Mock()
    n.registro = n._construir_registro()
    return n


def vaciar(nucleo):
    """Ejecuta la cola real hasta un centinela sin abrir micro ni UI."""
    nucleo._cola.put(None)
    nucleo._worker_comandos()
    assert nucleo._cola.unfinished_tasks == 0


def resultados(nucleo):
    return [llamada.args for llamada in nucleo.tarea_resultado_signal.emit.call_args_list]


def test_programado_normal_despacha_accion_una_vez(nucleo):
    nucleo.manos.abrir_programa.return_value = "Abriendo Spotify"
    nucleo.inyectar_pensamiento("abre spotify", "Música", 17)
    assert nucleo.manos.abrir_programa.call_count == 0

    vaciar(nucleo)

    nucleo.manos.abrir_programa.assert_called_once_with("spotify")
    nucleo.brain.generate.assert_not_called()
    assert resultados(nucleo) == [(17, True, "Ejecutada")]


@pytest.mark.parametrize("comando", ["macro:Nombre Exacto", "macro Nombre Exacto"])
@pytest.mark.parametrize("exito", [True, False])
def test_macro_programada_espera_resultado_y_conserva_nombre(nucleo, comando, exito):
    nucleo.motor_macros.ejecutar_macro.return_value = (exito, "detalle real")
    nucleo.inyectar_pensamiento(comando, "Rutina", 18)

    vaciar(nucleo)

    nucleo.motor_macros.ejecutar_macro.assert_called_once_with("Nombre Exacto", esperar=True)
    assert resultados(nucleo) == [(18, exito, "detalle real")]


def test_programado_fallo_de_handler_no_se_confirma_completado(nucleo):
    nucleo.manos.abrir_programa.side_effect = RuntimeError("fallo simulado")
    nucleo.inyectar_pensamiento("abre spotify", "Música", 19)
    vaciar(nucleo)
    assert resultados(nucleo) == [(19, False, "Falló la ejecución")]


@pytest.mark.parametrize("mensaje", ["No encontré 'spotify' en el sistema.",
                                    "[Error del Sistema]: fallo simulado"])
def test_programado_error_devuelto_por_controlador_no_confirma_exito(nucleo, mensaje):
    nucleo.manos.abrir_programa.return_value = mensaje
    nucleo.inyectar_pensamiento("abre spotify", "Música", 19)
    vaciar(nucleo)
    assert resultados(nucleo)[0][1] is False


def test_programado_cancelado_en_cola_envia_resultado_fallido(nucleo):
    nucleo.inyectar_pensamiento("abre spotify", "Música", 20)
    nucleo.cancelar_en_curso()
    assert resultados(nucleo) == [(20, False, "Cancelada antes de ejecutar")]
    assert nucleo._cola.empty()
    nucleo.manos.abrir_programa.assert_not_called()


@pytest.mark.parametrize("estado", ["ok", "bloqueado", "confirmar", "error"])
def test_terminal_programada_solo_confirma_comando_realmente_ejecutado(nucleo, estado):
    nucleo.terminal.ejecutar.return_value = estado, "salida"
    nucleo.inyectar_pensamiento("ejecuta en la terminal ECHO NASA", "Terminal", 21)
    vaciar(nucleo)
    nucleo.terminal.ejecutar.assert_called_once_with("ECHO NASA")
    assert resultados(nucleo)[0][1] is (estado == "ok")


def test_async_programada_difiere_ack_y_estado_hasta_terminar(nucleo, modulo):
    liberar = threading.Event()
    entro = threading.Event()
    hilos = []

    def trabajo():
        entro.set()
        assert liberar.wait(2)
        return "resultado"

    def procesar(texto, origen):
        hilos.append(nucleo._trabajo_en_turno(trabajo, lambda resultado: None))
        return True

    nucleo.procesar_comando = procesar
    nucleo.inyectar_pensamiento("operación diferida", "Diferida", 22)
    try:
        vaciar(nucleo)
        assert entro.wait(1)
        assert nucleo.pensando is True
        assert resultados(nucleo) == []
        estados = [c.args[2] for c in nucleo.comando_signal.emit.call_args_list]
        assert estados == [modulo.Estado.ENCOLADO, modulo.Estado.EJECUTANDO]
    finally:
        liberar.set()
        for hilo in hilos:
            hilo.join(2)
    assert resultados(nucleo) == [(22, True, "Ejecutada")]
    assert nucleo.comando_signal.emit.call_args.args[2] == modulo.Estado.TERMINADO


@pytest.mark.parametrize("cancelar", [False, True])
def test_async_programada_falla_o_cancela_sin_ack_positivo(nucleo, modulo, cancelar):
    liberar = threading.Event()
    entro = threading.Event()
    n = modulo.Comando("operación", tarea_id=23)
    nucleo._comando_en_curso = n
    mostrar = Mock()

    def trabajo():
        entro.set()
        assert liberar.wait(2)
        if not cancelar:
            raise RuntimeError("fallo tardío")
        return "respuesta tardía"

    hilo = nucleo._trabajo_en_turno(trabajo, mostrar)
    try:
        assert entro.wait(1)
        assert nucleo.pensando
        if cancelar:
            nucleo._invalidar_turno()
            assert not nucleo.pensando
    finally:
        liberar.set()
        hilo.join(2)
    assert not hilo.is_alive()
    mostrar.assert_not_called()
    assert len(resultados(nucleo)) == 1
    assert resultados(nucleo)[0][1] is False
    esperado = modulo.Estado.CANCELADO if cancelar else modulo.Estado.FALLIDO
    assert nucleo.comando_signal.emit.call_args.args[2] == esperado
    if cancelar:
        nucleo._responder.assert_not_called()


def test_simplificador_fallido_no_confirma_tarea_programada(nucleo, modulo):
    nucleo._comando_en_curso = modulo.Comando("simplifica", tarea_id=24)
    hilo = nucleo._trabajo_en_turno(lambda: (False, "sin IA"), lambda resultado: None)
    hilo.join(2)
    assert resultados(nucleo)[0][1] is False


def test_error_academico_devuelto_no_confirma_exito(nucleo, modulo):
    nucleo._comando_en_curso = modulo.Comando("explicame", tarea_id=25)
    hilo = nucleo._trabajo_academico(
        "Explicando", lambda: "No pude procesar la petición académica: sin IA")
    hilo.join(2)
    assert resultados(nucleo)[0][1] is False


@pytest.mark.parametrize("tipo", ["academico", "guia"])
def test_academico_y_guia_cancelados_no_responden_tarde(nucleo, tipo):
    entro = threading.Event()
    liberar = threading.Event()
    hilos = []
    real = nucleo._trabajo_en_turno

    def registrar(funcion, mostrar):
        hilo = real(funcion, mostrar)
        hilos.append(hilo)
        return hilo

    nucleo._trabajo_en_turno = registrar

    def trabajo(*args):
        entro.set()
        assert liberar.wait(2)
        return "resultado" if tipo == "academico" else (True, "pasos")

    try:
        if tipo == "academico":
            nucleo._trabajo_academico("Resumiendo", trabajo)
        else:
            nucleo.simplificador.iniciar_guia.side_effect = trabajo
            nucleo._h_simplifica_la_tarea("simplifica la tarea NASA", "simplifica la tarea nasa")
        assert entro.wait(1)
        assert nucleo.pensando
        nucleo._invalidar_turno()
    finally:
        liberar.set()
        for hilo in hilos:
            hilo.join(2)
    nucleo._responder.assert_not_called()


@pytest.mark.parametrize("fallar", [False, True])
def test_resumen_archivo_descarta_resultado_y_error_de_turno_cancelado(nucleo, fallar):
    nucleo.file_reader.extract_text.return_value = "Contenido NASA"

    def consultar(**kwargs):
        assert nucleo.pensando
        nucleo._invalidar_turno()
        if fallar:
            raise RuntimeError("error tardío")
        return "respuesta tardía"

    nucleo.brain.generate.side_effect = consultar
    assert nucleo._h_leer_o_abrir_archivo("resumen del archivo notas", "resumen del archivo notas") is False
    nucleo._responder.assert_not_called()


@pytest.mark.parametrize("nombre", ["Kalix", "Kalix,", "Kálix:"])
def test_nombre_inicial_no_desplaza_contenido_literal(nucleo, nombre):
    assert nucleo.procesar_comando(f"{nombre} copia al portapapeles Hola ANA y NASA") is True
    nucleo.ui_nativa.escribir_portapapeles.assert_called_once_with("Hola ANA y NASA")


@pytest.mark.parametrize("orden,metodo,argumentos", [
    ("escribe Hola ANA y NASA", "escribir_texto", ("Hola ANA y NASA",)),
    ("redacta iPhone API CamelCase", "escribir_texto", ("iPhone API CamelCase",)),
])
def test_escritura_conserva_mayusculas(nucleo, orden, metodo, argumentos):
    nucleo.procesar_comando("Kalix, " + orden)
    getattr(nucleo.manos, metodo).assert_called_once_with(*argumentos)


def test_recuerdo_y_archivo_conservan_mayusculas_y_texto_interior(nucleo):
    nucleo.brain.memory.remember.return_value = (True, "guardado")
    nucleo.procesar_comando("Kalix recuerda que mi API es NASA")
    nucleo.brain.memory.remember.assert_called_once_with("mi API es NASA")
    nucleo.procesar_comando("Kalix crea un archivo llamado README con el contenido Hola ANA crea un archivo")
    nucleo.file_controller.crear_archivo.assert_called_once_with(
        "README", "Hola ANA crea un archivo")


def test_traduccion_sin_tilde_no_conserva_fragmento_me(nucleo):
    nucleo._trabajo_academico = lambda etiqueta, funcion: funcion()
    nucleo.procesar_comando("Kalix, traduceme Hola ANA")
    nucleo.estudiante.traducir.assert_called_once_with(
        texto="Hola ANA", idioma="inglés", desde_pantalla=False)


@pytest.mark.parametrize("orden,metodo,contenido", [
    ("resuelve paso a paso X + x = NASA", "resolver_paso_a_paso", "X + x = NASA"),
    ("genera una cita de NASA y John Smith", "generar_cita", "NASA y John Smith"),
])
def test_contenido_academico_conserva_mayusculas(nucleo, orden, metodo, contenido):
    nucleo._trabajo_academico = lambda etiqueta, funcion: funcion()
    assert nucleo.procesar_comando("Kalix, " + orden) is True
    getattr(nucleo.estudiante, metodo).assert_called_once_with(contenido)


@pytest.mark.parametrize("orden", ["modo pelicula", "modo película"])
def test_escena_sin_tilde_coincide_con_intencion(nucleo, orden):
    nucleo.procesar_comando(orden)
    nucleo.iot.activate_scene.assert_called_once_with("cine")


def test_activate_sin_tilde_reanuda_escucha(nucleo):
    nucleo.modo_silencio = True
    nucleo.procesar_comando("Kalix, activate")
    assert nucleo.modo_silencio is False


def test_cancelar_con_coma_invalida_turno_sin_encolar(nucleo):
    nucleo.pensando = True
    assert nucleo.encolar("Kalix, cancelar") is None
    assert nucleo._turno == 1
    assert nucleo._cola.empty()


def test_nombre_no_es_prefijo_de_otra_palabra(nucleo):
    assert nucleo._sin_nombre("Kalixiano escribe NASA") == "Kalixiano escribe NASA"


def test_wake_word_con_tilde_descompuesta_respeta_limite_y_literal(nucleo):
    nucleo.config = SimpleNamespace(get=lambda categoria, clave: "José")
    assert nucleo.procesar_comando("Jose\u0301, escribe API") is True
    nucleo.manos.escribir_texto.assert_called_once_with("API")


def test_perdida_tardia_de_camara_desarma_entrada_de_gestos(nucleo, monkeypatch):
    bucle = SimpleNamespace(error="", arrancar=Mock(),
                            interprete=SimpleNamespace(diagnostico={"estado": "esperando_llave"}))
    constructor = Mock(return_value=bucle)
    monkeypatch.setitem(sys.modules, "gestos_camara", SimpleNamespace(BucleDeGestos=constructor))
    nucleo.bucle_gestos = None
    nucleo.vision = SimpleNamespace(camara=object())
    nucleo.gesto_signal = Mock()
    nucleo.estado_gestos_signal = Mock()
    nucleo._arrancar_gestos()
    assert nucleo.gestos_activos

    constructor.call_args.kwargs["al_fallar"]("Cámara desconectada")

    assert not nucleo.gestos_activos
    assert "Cámara desconectada" in nucleo.terminal_signal.emit.call_args.args[0]
    nucleo.registro.por_id = Mock()
    nucleo._ejecutar_gesto("gesto_clic")
    nucleo.registro.por_id.assert_not_called()


def test_fallo_de_gestos_al_arrancar_no_se_reactiva_por_carrera(nucleo, monkeypatch):
    bucle = SimpleNamespace(error="")

    def arrancar():
        bucle.error = "Cámara perdida durante el arranque"
        nucleo._fallo_de_gestos(bucle.error)

    bucle.arrancar = arrancar
    monkeypatch.setitem(sys.modules, "gestos_camara", SimpleNamespace(BucleDeGestos=lambda **kwargs: bucle))
    nucleo.bucle_gestos = None
    nucleo.vision = SimpleNamespace(camara=object())
    nucleo.gesto_signal = Mock()
    nucleo.estado_gestos_signal = Mock()
    with pytest.raises(RuntimeError, match="Cámara perdida"):
        nucleo._arrancar_gestos()
    assert not nucleo.gestos_activos


@pytest.fixture
def ventana():
    # El módulo completo no se importa: no arranca QApplication ni motores.
    fuente = RAIZ / "kalix_window.py"
    arbol = ast.parse(fuente.read_text(encoding="utf-8-sig"))
    clase = next(n for n in arbol.body if isinstance(n, ast.ClassDef) and n.name == "KalixWindow")
    clase.bases = []
    clase.body = [n for n in clase.body if isinstance(n, ast.FunctionDef)]
    arbol.body = [clase]
    espacio = {"__name__": "ventana_regresion", "os": os, "subprocess": subprocess,
               "RAIZ_KALIX": str(RAIZ)}
    exec(compile(arbol, str(fuente), "exec"), espacio)
    return espacio, object.__new__(espacio["KalixWindow"])


def test_freno_detiene_motor_del_hud(ventana):
    _, v = ventana
    v.neural = SimpleNamespace(freno_de_emergencia=lambda: [])
    v.motor_macros = Mock(grabando=False)
    hud = Mock(grabando=True)
    v.overlay = SimpleNamespace(motor_macros=hud)
    v.show_dynamic_widget = Mock()
    v._freno_de_emergencia()
    hud.detener_escucha.assert_called_once_with()
    assert "grabación del HUD" in v.show_dynamic_widget.call_args.args[1]


def test_window_solo_avisa_no_ejecuta_macro(ventana):
    _, v = ventana
    v.terminal_text = Mock()
    v.motor_macros = Mock()
    v._ejecutar_tarea_del_reloj("macro:Prueba", "Rutina", 10)
    v.motor_macros.ejecutar_macro.assert_not_called()


@pytest.mark.parametrize("empaquetado", [False, True])
def test_autostart_conserva_interprete_y_escapa_espacios(ventana, empaquetado, monkeypatch):
    import kalix_aplausos
    espacio, v = ventana
    ejecutable = r"C:\ruta con espacios\python.exe"
    registro = Mock(HKEY_CURRENT_USER=1, KEY_ALL_ACCESS=2, REG_SZ=3)
    espacio["winreg"] = registro
    espacio["kalix_aplausos"] = kalix_aplausos
    monkeypatch.setattr(kalix_aplausos.sys, "executable", ejecutable)
    monkeypatch.setattr(kalix_aplausos.sys, "frozen", empaquetado, raising=False)
    v.toggle_autostart(True)
    argumentos = [ejecutable]
    if not empaquetado:
        argumentos.append(str(RAIZ / "kalix_arranque.py"))
    assert registro.SetValueEx.call_args.args[-1] == subprocess.list2cmdline(argumentos)


def test_stop_cancela_escucha_invalida_turno_y_limita_wait(nucleo):
    nucleo.wait = Mock(return_value=False)
    nucleo.centinela_activo = nucleo.lector_continuo_activo = True
    assert nucleo.stop() is False
    assert not nucleo.running
    assert not nucleo.centinela_activo
    assert not nucleo.lector_continuo_activo
    assert nucleo._turno == 1
    nucleo.voice.cancelar_escucha.assert_called_once_with()
    nucleo.wait.assert_called_once_with(2000)


@pytest.fixture
def reloj():
    modulo = cargar_ast("kalix_scheduler")
    r = object.__new__(modulo.KalixScheduler)
    r.db = Mock()
    r._pendientes = {}
    r._reintentos = {}
    r._lock = threading.RLock()
    r.tarea_lista_signal = Mock()
    return r


def tarea(repeticion="una_vez"):
    return {"id": 31, "hora": "08:30", "descripcion": "Rutina", "comando": "macro:Prueba",
            "repeticion": repeticion, "dia_semana": 3, "ultima_ejecucion": ""}


def test_scheduler_emitir_no_consume_ni_duplica_tarea_pendiente(reloj):
    reloj.db.obtener_tareas_programadas.return_value = [tarea()]
    ahora = datetime(2026, 10, 1, 8, 30)
    reloj._revisar_agenda(ahora)
    reloj._revisar_agenda(ahora)
    reloj.tarea_lista_signal.emit.assert_called_once_with("macro:Prueba", "Rutina", 31)
    reloj.db.registrar_ejecucion.assert_not_called()
    reloj.db.marcar_tarea_completada.assert_not_called()


@pytest.mark.parametrize("repeticion", ["una_vez", "diaria"])
def test_scheduler_consumo_solo_tras_ack_positivo(reloj, repeticion):
    reloj.db.obtener_tareas_programadas.return_value = [tarea(repeticion)]
    reloj._revisar_agenda(datetime(2026, 10, 1, 8, 30))
    reloj.registrar_resultado(31, True, "completada")
    reloj.registrar_resultado(31, True, "ack duplicado")
    reloj.db.registrar_ejecucion.assert_called_once_with(31, "2026-10-01")
    assert reloj.db.marcar_tarea_completada.call_count == (1 if repeticion == "una_vez" else 0)
    reloj.db.registrar_evento.assert_called_once()
    assert reloj._pendientes == {}


def test_scheduler_fallo_preserva_tarea_y_evitar_retry_inmediato(reloj, monkeypatch):
    monotono = [100.0]
    monkeypatch.setattr(time, "monotonic", lambda: monotono[0])
    reloj.db.obtener_tareas_programadas.return_value = [tarea()]
    ahora = datetime(2026, 10, 1, 8, 30)
    reloj._revisar_agenda(ahora)
    reloj.registrar_resultado(31, False, "macro no encontrada")
    reloj.db.registrar_ejecucion.assert_not_called()
    reloj.db.marcar_tarea_completada.assert_not_called()
    assert reloj.db.registrar_evento.call_args.args[0] == "TAREA_FALLIDA"
    reloj._revisar_agenda(ahora)
    assert reloj.tarea_lista_signal.emit.call_count == 1
    monotono[0] = 131.0
    reloj._revisar_agenda(ahora)
    assert reloj.tarea_lista_signal.emit.call_count == 2


def test_centinela_cierra_camara_en_excepcion_y_evita_hilos_duplicados(nucleo):
    nucleo.centinela_activo = True
    nucleo.vision = Mock()
    nucleo.vision.check_presence.side_effect = RuntimeError("cámara caída")
    nucleo._sentinel_worker()
    nucleo.vision.start_camera.assert_called_once()
    nucleo.vision.stop_camera.assert_called_once()
    assert nucleo.centinela_activo is False

    # Si ya hay un hilo vivo y se apaga/enciende rápido, no crea un segundo hilo.
    bloqueo = threading.Event()
    vivos = []

    def worker_largo():
        vivos.append(threading.current_thread())
        bloqueo.wait(2)

    nucleo._sentinel_worker = worker_largo
    try:
        nucleo._h_activa_el_centinela("activa el centinela", "activa el centinela")
        nucleo._h_activa_el_centinela("activa el centinela", "activa el centinela")
        nucleo._h_activa_el_centinela("activa el centinela", "activa el centinela")
        assert len(vivos) == 1
    finally:
        nucleo.centinela_activo = False
        bloqueo.set()
        if nucleo._hilo_centinela is not None:
            nucleo._hilo_centinela.join(timeout=2)


def test_chat_y_archivo_no_lanzan_unbound_local_error_de_turno(nucleo, modulo):
    nucleo._chat_con_ia = modulo.NeuralThread._chat_con_ia.__get__(nucleo, modulo.NeuralThread)
    nucleo.config = SimpleNamespace(
        get=lambda cat, key, default=None: (_ for _ in ()).throw(RuntimeError("config rota"))
        if key == "auto_fallback" else "gemini"
    )
    assert nucleo._chat_con_ia("hola mundo") is False
    nucleo.terminal_signal.emit.assert_called()

    nucleo.file_reader.extract_text.return_value = "contenido válido"
    nucleo._pensando_con_ia = Mock(side_effect=RuntimeError("fallo antes del yield"))
    assert nucleo._h_leer_o_abrir_archivo("resumen del archivo notas", "resumen del archivo notas") is False
