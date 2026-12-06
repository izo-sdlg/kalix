"""Integración del candado con el despachador, sin construir motores reales."""
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from tests.test_prioridad_media_nucleo import modulo, nucleo  # noqa: F401


def preparar(nucleo):
    nucleo.gestos_activos = False
    nucleo._sesion_gestos = 0
    nucleo.bucle_gestos = None
    nucleo.gesto_signal = Mock()
    nucleo.estado_gestos_signal = Mock()
    nucleo.vision = SimpleNamespace(camara=object())


def test_el_arranque_real_exige_candado_y_comunica_el_estado(nucleo, monkeypatch):
    preparar(nucleo)
    import gestos_camara

    def arrancar(bucle):
        bucle.interprete.observar([], 0.0)

    monkeypatch.setattr(gestos_camara.BucleDeGestos, "arrancar", arrancar)
    nucleo._arrancar_gestos()
    assert nucleo.bucle_gestos.interprete.exigir_candado
    assert nucleo.bucle_gestos.interprete.exigir_pose_pellizco
    assert nucleo.bucle_gestos.interprete.confirmacion_apertura == 3
    assert nucleo.bucle_gestos.interprete.identidad_pareja_estricta
    assert nucleo.bucle_gestos.interprete.reposo_deslizamiento == 1.5
    assert nucleo.bucle_gestos.fps == 15
    assert nucleo.gestos_activos
    nucleo.estado_gestos_signal.emit.assert_called_with("esperando_llave")


@pytest.mark.parametrize("habilitado", [False, True])
def test_una_intencion_encolada_necesita_permiso_actual(nucleo, habilitado):
    preparar(nucleo)
    nucleo.gestos_activos = True
    nucleo.bucle_gestos = SimpleNamespace(
        interprete=SimpleNamespace(diagnostico={"habilitado": habilitado}))
    handler = Mock()
    nucleo.registro.por_id = Mock(return_value=SimpleNamespace(id="gesto_clic", handler=handler))
    nucleo._ejecutar_gesto("gesto_clic", nucleo._sesion_gestos)
    if habilitado:
        handler.assert_called_once_with("gesto_clic", "gesto_clic")
    else:
        handler.assert_not_called()
        nucleo.registro.por_id.assert_not_called()


def test_el_control_unificado_tambien_despacha_las_pestanas(nucleo):
    preparar(nucleo)
    nucleo.gestos_activos = True
    nucleo.bucle_gestos = SimpleNamespace(
        _modo_puntero=True, interprete=SimpleNamespace(diagnostico={"habilitado": True}))
    handler = Mock()
    nucleo.registro.por_id = Mock(return_value=SimpleNamespace(
        id="gesto_pestana_siguiente", handler=handler))
    nucleo._ejecutar_gesto("gesto_pestana_siguiente", nucleo._sesion_gestos)
    handler.assert_called_once_with("gesto_pestana_siguiente", "gesto_pestana_siguiente")


def test_apagar_desarma_antes_de_detener_el_hilo(nucleo):
    preparar(nucleo)
    nucleo.gestos_activos = True

    def parar():
        assert not nucleo.gestos_activos
        nucleo.estado_gestos_signal.emit.assert_called_with("apagado")

    nucleo.bucle_gestos = SimpleNamespace(parar=Mock(side_effect=parar))
    nucleo._parar_gestos()
    nucleo.bucle_gestos.parar.assert_called_once()


def test_el_cierre_del_nucleo_tambien_detiene_gestos(nucleo):
    preparar(nucleo)
    nucleo.gestos_activos = True
    nucleo.bucle_gestos = SimpleNamespace(parar=Mock())
    nucleo.wait = Mock(return_value=True)
    assert nucleo.stop()
    assert not nucleo.gestos_activos
    nucleo.bucle_gestos.parar.assert_called_once()
    nucleo.estado_gestos_signal.emit.assert_called_with("apagado")


@pytest.mark.parametrize("corte", ["apagado", "freno", "fallo"])
def test_reactivar_no_ejecuta_intenciones_encoladas_de_la_sesion_anterior(
        nucleo, monkeypatch, corte):
    preparar(nucleo)
    import gestos_camara
    from tests.test_gestos import mano
    from gestos_engine import LLAVE

    def arrancar(bucle):
        bucle.interprete.observar([mano(LLAVE, x=.15), mano(x=.7)], 0.)

    monkeypatch.setattr(gestos_camara.BucleDeGestos, "arrancar", arrancar)
    nucleo._arrancar_gestos()
    viejo = nucleo.bucle_gestos
    viejo.al_emitir("gesto_clic")
    pendiente = nucleo.gesto_signal.emit.call_args.args
    handler = Mock()
    nucleo.registro.por_id = Mock(return_value=SimpleNamespace(id="gesto_clic", handler=handler))
    if corte == "freno":
        nucleo._descartar_pendientes = Mock(return_value=[])
        nucleo.cancelar_en_curso = Mock(return_value=0)
        nucleo.autopilot = SimpleNamespace(activo=False)
        nucleo.motor_macros = Mock(grabando=False)
        nucleo.motor_macros.cancelar_reproduccion.return_value = False
        nucleo.centinela_activo = nucleo.lector_continuo_activo = False
        assert "el control por gestos" in nucleo.freno_de_emergencia()
    elif corte == "fallo":
        viejo.al_fallar("Cámara perdida")
    else:
        nucleo._parar_gestos()
    nucleo._arrancar_gestos()
    nucleo._ejecutar_gesto(*pendiente)
    handler.assert_not_called()
    # Un aviso tardío del hilo viejo tampoco pertenece a la nueva sesión.
    viejo.al_emitir("gesto_clic")
    nucleo._ejecutar_gesto(*nucleo.gesto_signal.emit.call_args.args)
    handler.assert_not_called()
    estados = nucleo.estado_gestos_signal.emit.call_count
    viejo.al_estado("apagado")
    viejo.al_fallar("Fallo tardío de la cámara anterior")
    assert nucleo.gestos_activos
    assert nucleo.estado_gestos_signal.emit.call_count == estados
    nucleo.bucle_gestos.al_emitir("gesto_clic")
    nucleo._ejecutar_gesto(*nucleo.gesto_signal.emit.call_args.args)
    handler.assert_called_once_with("gesto_clic", "gesto_clic")


def test_un_arranque_fallido_descarta_los_avisos_tardios(nucleo, monkeypatch):
    preparar(nucleo)
    import gestos_camara

    def arrancar(bucle):
        raise RuntimeError("El detector no estuvo listo a tiempo")

    monkeypatch.setattr(gestos_camara.BucleDeGestos, "arrancar", arrancar)
    with pytest.raises(RuntimeError, match="no estuvo listo"):
        nucleo._arrancar_gestos()
    nucleo.estado_gestos_signal.emit.assert_called_once_with("apagado")
    nucleo.bucle_gestos.al_estado("armado")
    nucleo.bucle_gestos.al_fallar("Fallo después del tiempo de espera")
    nucleo.bucle_gestos.al_emitir("gesto_clic")
    nucleo._ejecutar_gesto(*nucleo.gesto_signal.emit.call_args.args)
    assert not nucleo.gestos_activos
    nucleo.estado_gestos_signal.emit.assert_called_once_with("apagado")


def test_qt_descarta_un_clic_pendiente_tras_apagar_y_reactivar(nucleo, monkeypatch):
    # Carga las señales y métodos reales, sin los imports ni motores pesados.
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PyQt6.QtCore import QThread, Qt, pyqtSignal
    from PyQt6.QtWidgets import QApplication
    from tests.test_prioridad_media_nucleo import cargar_ast
    import gestos_camara
    from tests.test_gestos import mano
    from gestos_engine import LLAVE

    app = QApplication.instance() or QApplication([])
    clase = cargar_ast("kalix_neural", QThread=QThread, pyqtSignal=pyqtSignal).NeuralThread
    real = clase.__new__(clase)
    QThread.__init__(real)
    preparar(nucleo)
    for nombre, valor in nucleo.__dict__.items():
        if not nombre.endswith("_signal"):
            setattr(real, nombre, valor)
    handler = Mock()
    real.registro.por_id = Mock(return_value=SimpleNamespace(id="gesto_clic", handler=handler))
    real.gesto_signal.connect(real._ejecutar_gesto, Qt.ConnectionType.QueuedConnection)

    def arrancar(bucle):
        bucle.interprete.observar([mano(LLAVE, x=.15), mano(x=.7)], 0.)

    monkeypatch.setattr(gestos_camara.BucleDeGestos, "arrancar", arrancar)
    real._arrancar_gestos()
    real.bucle_gestos.al_emitir("gesto_clic")
    handler.assert_not_called()  # Todavía está pendiente en la cola real de Qt.
    real._parar_gestos()
    real._arrancar_gestos()
    app.processEvents()
    handler.assert_not_called()
    real.bucle_gestos.al_emitir("gesto_clic")
    app.processEvents()
    handler.assert_called_once_with("gesto_clic", "gesto_clic")
    real._parar_gestos()
