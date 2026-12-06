"""Cancelación de pendientes: APIs reales sobre colaboradores temporales/falsos."""
import queue
import time
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from tests.test_prioridad_media_nucleo import modulo, nucleo, ventana
from terminal_agent import TerminalAgent
from comms_manager import CommsManager


def preparar(nucleo, tmp_path, tipos):
    nucleo.terminal = TerminalAgent(str(tmp_path), nivel_seguridad="normal")
    nucleo.terminal._ejecutar_real = Mock(return_value=("ok", "Ejecutado"))
    nucleo.comms = CommsManager(google_agent=Mock())
    nucleo.comms._enviar_correo = Mock(return_value="Enviado")
    nucleo._confirmacion_pendiente = None
    accion = Mock()
    if "accion" in tipos:
        nucleo._confirmacion_pendiente = dict(descripcion="Apagar", accion=accion, creado=time.time())
    if "terminal" in tipos:
        assert nucleo.terminal.ejecutar("del temporal.txt")[0] == "confirmar"
    if "correo" in tipos:
        assert nucleo.comms.preparar_envio("correo", "usuario@example.invalid", "Mensaje de prueba")[0]
    return accion


def no_ejecutar(nucleo, accion):
    nucleo._h_confirmar("confirmar", "confirmar")
    nucleo._h_confirmar_comando("confirmar comando", "confirmar comando")
    nucleo._h_confirmar_envio("confirmar envío", "confirmar envío")
    accion.assert_not_called()
    nucleo.terminal._ejecutar_real.assert_not_called()
    nucleo.comms._enviar_correo.assert_not_called()
    assert nucleo._confirmacion_pendiente is None
    assert not nucleo.terminal.hay_pendiente()
    assert not nucleo.comms.hay_borrador_pendiente()


@pytest.mark.parametrize("tipos", [("accion",), ("terminal",), ("correo",), ("accion", "terminal", "correo")])
@pytest.mark.parametrize("ruta", ["aviso_hablando", "cancelar_normal", "freno"])
def test_cancelar_desarma_todo_y_no_deja_confirmacion_ejecutable(nucleo, tmp_path, tipos, ruta):
    accion = preparar(nucleo, tmp_path, tipos)
    if ruta == "aviso_hablando":
        nucleo.voice.is_speaking = True
        assert nucleo.encolar("Kalix, cancelar") is None
        assert nucleo._cola.empty()
    elif ruta == "cancelar_normal":
        nucleo._h_cancelar("cancelar", "cancelar")
    else:
        nucleo.autopilot = Mock(activo=False)
        nucleo.motor_macros.grabando = False
        nucleo.centinela_activo = nucleo.gestos_activos = nucleo.lector_continuo_activo = False
        resumen = nucleo.freno_de_emergencia()
        assert len(resumen) >= len(tipos)
    no_ejecutar(nucleo, accion)


def test_cancelacion_mientras_se_emite_el_aviso_no_arma_de_nuevo(nucleo, tmp_path):
    preparar(nucleo, tmp_path, ())
    valores = {("Automation", "confirm_destructive"): True,
               ("Voice", "wake_word"): "kalix"}
    nucleo.config = SimpleNamespace(get=lambda *clave: valores.get(clave))
    nucleo.voice.is_speaking = True
    accion = Mock()
    nucleo._responder.side_effect = lambda *a, **kw: nucleo.encolar("cancelar")
    nucleo._pedir_confirmacion("Apagar", accion)
    nucleo._responder.side_effect = None
    no_ejecutar(nucleo, accion)


@pytest.mark.parametrize("general", [True, False])
def test_confirmacion_terminal_relee_seguridad_actual(nucleo, tmp_path, general):
    preparar(nucleo, tmp_path, ("terminal",))
    nucleo.config = SimpleNamespace(get=lambda *clave: "estricto")
    if general:
        nucleo._h_confirmar("confirmar", "confirmar")
    else:
        nucleo._h_confirmar_comando("confirmar comando", "confirmar comando")
    nucleo.terminal._ejecutar_real.assert_not_called()
    assert nucleo.terminal.nivel_seguridad == "estricto"
    assert not nucleo.terminal.hay_pendiente()


def test_freno_cancela_reproducciones_de_los_tres_motores(ventana):
    neural = Mock()
    neural.freno_de_emergencia.return_value = []
    motores = [Mock(grabando=False), Mock(grabando=False)]
    _, v = ventana
    v.neural = neural
    v.motor_macros = motores[0]
    v.overlay = SimpleNamespace(motor_macros=motores[1])
    v.show_dynamic_widget = Mock()
    v._freno_de_emergencia()
    neural.freno_de_emergencia.assert_called_once()
    for motor in motores:
        motor.cancelar_reproduccion.assert_called_once()


def test_freno_neural_cancela_macro_directa(nucleo, tmp_path):
    preparar(nucleo, tmp_path, ())
    nucleo.autopilot = Mock(activo=True)
    nucleo.motor_macros.grabando = False
    nucleo.centinela_activo = nucleo.gestos_activos = nucleo.lector_continuo_activo = False
    nucleo.freno_de_emergencia()
    nucleo.autopilot.detener.assert_called_once()
    nucleo.motor_macros.cancelar_reproduccion.assert_called_once()
