"""K17: cancelación cooperativa de macros y piloto con entradas ficticias."""
import ast
import json
import queue
import threading
import time
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

RAIZ = Path(__file__).resolve().parent.parent


def clase_real(archivo, nombre, entorno):
    arbol = ast.parse((RAIZ / archivo).read_text(encoding="utf-8-sig"))
    nodo = next(n for n in arbol.body if isinstance(n, ast.ClassDef) and n.name == nombre)
    exec(compile(ast.Module(body=[nodo], type_ignores=[]), archivo, "exec"), entorno)
    return entorno[nombre]


def esperar(condicion):
    fin = time.monotonic() + 1
    while time.monotonic() < fin:
        if condicion():
            return True
        time.sleep(0.005)
    return False


class CancelacionObservada:
    """Event real; el test sabe cuándo comienza un delay interrumpible."""
    def __init__(self):
        self.evento = threading.Event()
        self.en_delay = threading.Event()
        self.esperas = []

    def set(self):
        self.evento.set()

    def is_set(self):
        return self.evento.is_set()

    def wait(self, timeout=None):
        self.esperas.append(timeout)
        if timeout is not None and timeout >= 0.5:
            self.en_delay.set()
        return self.evento.wait(timeout)


class Entrada:
    def __init__(self):
        self.abiertas = set()
        self.acciones = []
        self.al_presionar = None
        self.al_soltar = None
        self.al_posicionar = None
        self._position = (0, 0)

    def press(self, tecla):
        self.acciones.append(("press", tecla))
        self.abiertas.add(tecla)
        if self.al_presionar:
            self.al_presionar(tecla)

    def release(self, tecla):
        if self.al_soltar:
            self.al_soltar(tecla)
        self.acciones.append(("release", tecla))
        self.abiertas.discard(tecla)

    @property
    def position(self):
        return self._position

    @position.setter
    def position(self, posicion):
        self._position = posicion
        self.acciones.append(("position", posicion))
        if self.al_posicionar:
            self.al_posicionar()


def tecla(nombre, retraso=0, soltar=False):
    return dict(tipo="teclado_release" if soltar else "teclado_press",
                tecla=nombre, retraso=retraso)


def boton(retraso=0):
    return dict(tipo="raton_click", x=10, y=20, boton="left", pressed=True, retraso=retraso)


@pytest.fixture
def motores():
    cancelaciones = []

    def nuevo_evento():
        evento = CancelacionObservada()
        cancelaciones.append(evento)
        return evento

    hilos = SimpleNamespace(Event=nuevo_evento, Lock=threading.Lock,
                            RLock=threading.RLock, Thread=threading.Thread)
    entorno = dict(threading=hilos, queue=queue, json=json,
                   time=SimpleNamespace(monotonic=time.monotonic,
                                        sleep=lambda *a: pytest.fail("sleep no es cancelable")),
                   KeyboardController=Entrada, MouseController=Entrada,
                   KalixDatabase=lambda: None, Button=SimpleNamespace(left="left"))
    clase = clase_real("macro_engine.py", "MacroEngine", entorno)
    motor = clase()
    motor._string_a_tecla = lambda valor: valor
    motor.db = SimpleNamespace(cargar_macro=lambda nombre: [json.dumps([tecla("normal")])])
    piloto_clase = clase_real("autopilot_engine.py", "AutopilotEngine", dict(
        threading=hilos, json=json, time=entorno["time"]))
    piloto = piloto_clase(motor)
    yield motor, piloto, cancelaciones, entorno
    piloto.detener()
    motor.cancelar_reproduccion()
    if piloto._hilo:
        piloto._hilo.join(timeout=1)


def test_detener_piloto_interrumpe_delay_y_libera_entradas_sin_evento_tardio(motores):
    motor, piloto, _, _ = motores
    eventos = [tecla("ctrl"), boton(), tecla("tardía", retraso=1)]
    motor.db.cargar_macro = lambda nombre: [json.dumps(eventos)]
    assert piloto.iniciar("prueba", repeticiones=3, pausa_entre_ciclos=0)[0]
    assert piloto._cancelacion.en_delay.wait(1)

    piloto.detener()
    piloto._hilo.join(timeout=1)

    assert not piloto._hilo.is_alive()
    assert not piloto.activo and piloto.ciclos_completados == 0
    assert motor.teclado.acciones == [("press", "ctrl"), ("release", "ctrl")]
    assert ("press", "left") in motor.raton.acciones
    assert ("release", "left") in motor.raton.acciones
    assert not motor.teclado.abiertas and not motor.raton.abiertas
    assert not motor.reproduciendo


def test_detener_interrumpe_pausa_entre_ciclos(motores):
    motor, piloto, _, _ = motores
    assert piloto.iniciar("prueba", repeticiones=3, pausa_entre_ciclos=1)[0]
    assert piloto._cancelacion.en_delay.wait(1)
    assert piloto.ciclos_completados == 1

    piloto.detener()
    piloto._hilo.join(timeout=1)

    assert not piloto._hilo.is_alive()
    assert piloto.ciclos_completados == 1
    assert motor.teclado.acciones == [("press", "normal"), ("release", "normal")]


def test_detener_desde_primer_evento_del_piloto_impide_el_segundo(motores):
    motor, piloto, _, _ = motores
    motor.db.cargar_macro = lambda nombre: [json.dumps([tecla("ctrl"), tecla("tardía")])]
    motor.teclado.al_presionar = lambda tecla: piloto.detener()
    assert piloto.iniciar("prueba", repeticiones=2, pausa_entre_ciclos=0)[0]
    piloto._hilo.join(timeout=1)
    assert not piloto._hilo.is_alive()
    assert piloto.ciclos_completados == 0
    assert motor.teclado.acciones == [("press", "ctrl"), ("release", "ctrl")]


def test_cancelar_desde_press_no_emite_siguiente_evento_aunque_delay_sea_cero(motores):
    motor, _, _, _ = motores
    motor.teclado.al_presionar = lambda tecla: motor.cancelar_reproduccion()
    assert motor._reproducir([tecla("ctrl"), tecla("tardía"), boton()]) is False
    assert motor.teclado.acciones == [("press", "ctrl"), ("release", "ctrl")]
    assert motor.raton.acciones == []
    assert not motor.reproduciendo


def test_cancelar_despues_de_posicionar_no_emite_click_y_libera_tecla(motores):
    motor, _, _, _ = motores
    motor.raton.al_posicionar = lambda: motor.cancelar_reproduccion()
    assert motor._reproducir([tecla("ctrl"), boton(), tecla("tardía")]) is False
    assert motor.raton.acciones == [("position", (10, 20))]
    assert motor.teclado.acciones == [("press", "ctrl"), ("release", "ctrl")]


def test_cancelar_durante_carga_db_no_arranca_macro(motores):
    motor, _, _, _ = motores
    dentro, soltar = threading.Event(), threading.Event()

    def cargar(nombre):
        dentro.set()
        assert soltar.wait(1)
        return [json.dumps([tecla("tardía")])]

    motor.db.cargar_macro = cargar
    resultados = []
    hilo = threading.Thread(target=lambda: resultados.append(motor.ejecutar_macro("prueba", esperar=True)))
    hilo.start()
    try:
        assert dentro.wait(1)
        assert motor.reproduciendo
        assert motor.cancelar_reproduccion()
    finally:
        soltar.set()
        hilo.join(timeout=1)
    assert not hilo.is_alive()
    assert resultados == [(False, "La macro fue cancelada.")]
    assert motor.teclado.acciones == [] and not motor.reproduciendo


def test_encargo_asincrono_se_cancela_antes_de_que_su_hilo_arranque(motores):
    motor, _, _, entorno = motores
    diferidos = []

    class HiloDiferido:
        def __init__(self, target, args, **kwargs):
            self.target, self.args = target, args
            diferidos.append(self)

        def start(self):
            pass

        def ejecutar(self):
            return self.target(*self.args)

    anterior = entorno["threading"].Thread
    entorno["threading"].Thread = HiloDiferido
    try:
        assert motor.ejecutar_macro("prueba") == (True, "Ejecutando...")
        assert motor.reproduciendo
        assert motor.cancelar_reproduccion()
        assert diferidos[0].ejecutar() is False
        assert motor.teclado.acciones == [] and not motor.reproduciendo
    finally:
        entorno["threading"].Thread = anterior


def test_freno_cancela_ejecucion_y_cola_permite_encargo_nuevo(motores):
    motor, _, cancelaciones, _ = motores
    resultados = []
    primero = threading.Thread(target=lambda: resultados.append(
        motor._reproducir([tecla("ctrl"), tecla("tardía", retraso=1)])))
    primero.start()
    assert esperar(lambda: len(cancelaciones) >= 2)
    assert cancelaciones[-1].en_delay.wait(1)
    segundo = threading.Thread(target=lambda: resultados.append(motor._reproducir([tecla("en cola")])))
    segundo.start()
    try:
        assert esperar(lambda: len(motor._reproducciones) == 2)
        assert motor.cancelar_reproduccion()
    finally:
        motor.cancelar_reproduccion()
        primero.join(timeout=1)
        segundo.join(timeout=1)
    assert not primero.is_alive() and not segundo.is_alive()
    assert resultados == [False, False]
    assert motor.teclado.acciones == [("press", "ctrl"), ("release", "ctrl")]
    assert motor.ejecutar_macro("prueba", esperar=True) == (True, "Macro completada.")
    assert motor.teclado.acciones[-2:] == [("press", "normal"), ("release", "normal")]


def test_piloto_no_reinicia_mientras_el_ciclo_cancelado_libera_teclas(motores):
    motor, piloto, _, _ = motores
    dentro, soltar = threading.Event(), threading.Event()
    motor.db.cargar_macro = lambda nombre: [json.dumps([tecla("ctrl"), tecla("tardía", retraso=1)])]

    def liberar(tecla):
        motor.teclado.al_soltar = None
        dentro.set()
        assert soltar.wait(1)

    motor.teclado.al_soltar = liberar
    assert piloto.iniciar("vieja", repeticiones=2)[0]
    assert piloto._cancelacion.en_delay.wait(1)
    piloto.detener()
    try:
        assert dentro.wait(1)
        assert motor.esperar_liberacion(timeout=0) is False
        ok, mensaje = piloto.iniciar("nueva", repeticiones=1)
        assert not ok and "todavía está terminando" in mensaje
        assert piloto.macro_actual == "vieja"
    finally:
        soltar.set()
        piloto._hilo.join(timeout=1)
    assert not piloto._hilo.is_alive()
    assert motor.esperar_liberacion(timeout=0) is True
    motor.db.cargar_macro = lambda nombre: [json.dumps([tecla("normal")])]
    assert piloto.iniciar("nueva", repeticiones=1)[0]
    piloto._hilo.join(timeout=1)
    assert not piloto._hilo.is_alive()
    assert piloto.macro_actual == "nueva" and piloto.ciclos_completados == 1


def test_cancelacion_especifica_del_piloto_no_cancela_otra_ejecucion(motores):
    motor, _, _, _ = motores
    ajena, piloto = threading.Event(), threading.Event()
    with motor._reproduccion_lock:
        motor._reproducciones.update([ajena, piloto])
    assert motor.cancelar_reproduccion(piloto)
    assert piloto.is_set() and not ajena.is_set()
    assert motor.cancelar_reproduccion()
    assert ajena.is_set()
    with motor._reproduccion_lock:
        motor._reproducciones.clear()


def test_macro_sincrona_cancelada_devuelve_false_y_detalle_real(motores):
    motor, _, _, _ = motores
    motor.teclado.al_presionar = lambda tecla: motor.cancelar_reproduccion()
    assert motor.ejecutar_macro("prueba", esperar=True) == (False, "La macro fue cancelada.")
    assert not motor.teclado.abiertas and not motor.reproduciendo


def test_macro_fallida_conserva_bool_y_limpieza_de_k16(motores):
    motor, _, _, _ = motores
    fallos = [True]

    def fallo_unico(tecla):
        if fallos:
            fallos.pop()
            raise OSError("release falló una vez")

    motor.teclado.al_soltar = fallo_unico
    assert motor._reproducir([tecla("ctrl"), tecla("ctrl", soltar=True)]) is False
    assert not motor.teclado.abiertas
    assert motor.cancelar_reproduccion() is False


def metodos_reales(archivo, nombre, metodos, **entorno):
    """Métodos de integración sin imports, QWidget, QThread ni constructores."""
    arbol = ast.parse((RAIZ / archivo).read_text(encoding="utf-8-sig"))
    nodo = next(n for n in arbol.body if isinstance(n, ast.ClassDef) and n.name == nombre)
    nodo.bases = []
    nodo.body = [n for n in nodo.body if isinstance(n, ast.FunctionDef) and n.name in metodos]
    exec(compile(ast.Module(body=[nodo], type_ignores=[]), archivo, "exec"), entorno)
    return entorno[nombre]()


def preparar_freno_neural(motor):
    nucleo = metodos_reales("kalix_neural.py", "NeuralThread", ["freno_de_emergencia", "stop"])
    nucleo.motor_macros = motor
    nucleo.autopilot = Mock(activo=False)
    nucleo._descartar_pendientes = Mock(return_value=[])
    nucleo.cancelar_en_curso = Mock(return_value=0)
    nucleo._invalidar_turno = Mock()
    nucleo.centinela_activo = nucleo.gestos_activos = nucleo.lector_continuo_activo = False
    nucleo.terminal_signal = Mock()
    return nucleo


@pytest.mark.parametrize("ruta", ["neural", "ventana", "hud"])
def test_freno_cancela_macro_aunque_detener_grabacion_falle(motores, ruta):
    motor, _, cancelaciones, _ = motores
    motor.grabando = True
    motor.detener_escucha = Mock(side_effect=OSError("listener no pudo detenerse"))
    resultados = []
    hilo = threading.Thread(target=lambda: resultados.append(
        motor._reproducir([tecla("ctrl"), tecla("tardía", retraso=1)])))
    hilo.start()
    assert esperar(lambda: len(cancelaciones) >= 2)
    assert cancelaciones[-1].en_delay.wait(1)
    try:
        if ruta == "neural":
            preparar_freno_neural(motor).freno_de_emergencia()
        else:
            ventana = metodos_reales("kalix_window.py", "KalixWindow", ["_freno_de_emergencia"])
            ventana.neural = Mock()
            ventana.neural.freno_de_emergencia.return_value = []
            ventana.motor_macros = motor if ruta == "ventana" else Mock(grabando=False)
            ventana.overlay = SimpleNamespace(motor_macros=motor if ruta == "hud" else Mock(grabando=False))
            ventana.show_dynamic_widget = Mock()
            ventana._freno_de_emergencia()
        hilo.join(timeout=1)
        assert not hilo.is_alive()
        assert resultados == [False]
        assert motor.teclado.acciones == [("press", "ctrl"), ("release", "ctrl")]
        motor.detener_escucha.assert_called_once()
    finally:
        motor.cancelar_reproduccion()
        hilo.join(timeout=1)


def test_freno_ventana_cancela_sus_motores_si_freno_neural_falla():
    ventana = metodos_reales("kalix_window.py", "KalixWindow", ["_freno_de_emergencia"])
    ventana.neural = Mock()
    ventana.neural.freno_de_emergencia.side_effect = RuntimeError("fallo del núcleo")
    ventana.motor_macros = Mock(grabando=False)
    ventana.overlay = SimpleNamespace(motor_macros=Mock(grabando=False))
    ventana.show_dynamic_widget = Mock()
    ventana._freno_de_emergencia()
    ventana.motor_macros.cancelar_reproduccion.assert_called_once_with()
    ventana.overlay.motor_macros.cancelar_reproduccion.assert_called_once_with()


def test_apagado_hablado_frena_avisa_y_emite_senal_sin_salir_del_worker():
    orden = []
    nucleo = metodos_reales("kalix_neural.py", "NeuralThread", ["procesar_comando"],
        normalizar_intencion=lambda texto: texto,
        os=SimpleNamespace(_exit=lambda *a: pytest.fail("salida directa desde trabajador")))
    nucleo._sin_nombre = lambda texto: texto
    nucleo._es_apagado_de_emergencia = lambda texto: True
    nucleo.terminal_signal = Mock()
    nucleo.running = True
    nucleo.freno_de_emergencia = lambda: orden.append("freno")
    nucleo._responder = lambda *a, **kw: orden.append(("aviso", kw["bloqueante"]))
    nucleo.apagado_signal = SimpleNamespace(emit=lambda: orden.append(("senal", nucleo.running)))

    assert nucleo.procesar_comando("apágate", origen="texto") is True
    assert orden == ["freno", ("aviso", True), ("senal", False)]


def test_senal_apagado_se_conecta_al_cierre_antes_de_arrancar_neural():
    neural = Mock()
    neural.apagado_signal = Mock()
    timer = Mock()
    ventana = metodos_reales("kalix_window.py", "KalixWindow", ["_start_neural_engine"],
                            NeuralThread=lambda: neural,
                            QTimer=Mock(return_value=timer))
    for nombre in ("_update_terminal", "close_application", "show_dynamic_widget", "_actualizar_estado_gestos",
                   "_update_widget_progress", "_on_estado_de_comando", "_vigilar_voz",
                   "_arrancar_lector_nivel", "_refrescar_chips", "_actualizar_vista_gestos",
                   "_ocultar_barra_trabajo", "_on_estado_ia", "_on_progreso_trabajo"):
        setattr(ventana, nombre, Mock())

    def arrancar():
        neural.apagado_signal.connect.assert_called_once_with(ventana.close_application)

    neural.start.side_effect = arrancar
    ventana._start_neural_engine()
    neural.start.assert_called_once_with()


@pytest.mark.parametrize("fallo_freno", [False, True])
def test_cierre_ventana_corta_los_tres_motores_antes_de_cualquier_espera(fallo_freno):
    orden = []
    ventana = metodos_reales("kalix_window.py", "KalixWindow", ["_liberar_recursos"])
    ventana._detener_lector_nivel = lambda: orden.append("hardware")
    motores = [Mock(grabando=True) for _ in range(3)]
    for indice, motor in enumerate(motores):
        motor.cancelar_reproduccion.side_effect = lambda i=indice: orden.append(("corte", i))

        def esperar_liberacion(timeout, i=indice):
            assert [evento for evento in orden if isinstance(evento, tuple) and evento[0] == "corte"] == [
                ("corte", 0), ("corte", 1), ("corte", 2)]
            assert timeout == 0.5
            orden.append(("espera", i))
            return True

        motor.esperar_liberacion.side_effect = esperar_liberacion
        motor.detener_escucha.side_effect = OSError("listener roto") if indice == 0 else None
    neural = Mock()
    neural.motor_macros = motores[2]
    neural.running = True

    def frenar():
        assert neural.running is False
        orden.append("freno")
        if fallo_freno:
            raise RuntimeError("fallo en otro componente")
        return []

    neural.freno_de_emergencia.side_effect = frenar
    ventana.neural = neural
    ventana.motor_macros = motores[0]
    ventana.overlay = SimpleNamespace(motor_macros=motores[1])
    ventana._liberar_recursos()
    assert orden == ["freno", ("corte", 0), ("corte", 1), ("corte", 2),
                     ("espera", 0), ("espera", 1), ("espera", 2), "hardware"]
    for motor in motores:
        motor.detener_escucha.assert_called_once_with()
    neural.stop.assert_called_once_with()


def test_stop_neural_cancela_macro_y_espera_liberacion_aunque_piloto_falle(motores):
    motor, _, cancelaciones, _ = motores
    nucleo = preparar_freno_neural(motor)
    nucleo.running = True
    nucleo.autopilot.detener.side_effect = RuntimeError("piloto roto")
    nucleo.voice = Mock()
    nucleo._cola = queue.Queue()
    nucleo.wait = Mock(return_value=True)
    resultados = []
    hilo = threading.Thread(target=lambda: resultados.append(
        motor._reproducir([tecla("ctrl"), tecla("tardía", retraso=1)])))
    hilo.start()
    try:
        assert esperar(lambda: len(cancelaciones) >= 2)
        assert cancelaciones[-1].en_delay.wait(1)
        assert nucleo.stop() is True
        hilo.join(timeout=1)
        assert not hilo.is_alive()
        assert resultados == [False]
        assert not motor.teclado.abiertas and not motor.reproduciendo
        assert nucleo.running is False
        nucleo.voice.cancelar_escucha.assert_called_once_with()
        nucleo.wait.assert_called_once_with(2000)
        assert nucleo._cola.get_nowait() is None
    finally:
        motor.cancelar_reproduccion()
        hilo.join(timeout=1)

