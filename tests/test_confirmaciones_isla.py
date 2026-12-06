"""Confirmaciones por solicitud, con envíos y ejecución de comandos simulados."""
import time
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from PyQt6.QtCore import QObject, pyqtSignal

from comms_manager import CommsManager
from kalix_confirmaciones import RevisionOrden
from terminal_agent import TerminalAgent
from test_interfaz import app, config_aislada, ventana
from tests.test_prioridad_media_nucleo import modulo, nucleo, vaciar


class Senales(QObject):
    comando = pyqtSignal(str, str, str)


@pytest.fixture
def pendientes(nucleo, tmp_path):
    nucleo.comms = CommsManager(google_agent=Mock())
    nucleo.terminal = TerminalAgent(str(tmp_path), nivel_seguridad="normal")
    nucleo.terminal._ejecutar_real = Mock(return_value="Simulado")
    nucleo.config.get = lambda categoria, clave: {"confirm_destructive": True, "confirm_timeout": 60,
                                                 "security_level": "normal"}.get(clave)
    accion = Mock(return_value="Revisión simulada")
    nucleo._pedir_confirmacion("Acción de ejemplo", accion)
    nucleo.comms.preparar_envio("correo", "ana@example.invalid", "Primera versión", "Borrador")
    nucleo.terminal.ejecutar("date 10/01/2026")
    return nucleo, accion


def test_decisiones_de_isla_solo_resuelven_la_solicitud_revisada(pendientes):
    n, accion = pendientes
    envio, terminal, sistema = n.confirmaciones_para_isla()
    n.decidir_desde_isla(envio, True)
    n.decidir_desde_isla(envio, True)
    n.decidir_desde_isla(terminal, False)
    accion.assert_not_called()
    n.comms.google.enviar_correo.assert_not_called()
    vaciar(n)
    n.comms.google.enviar_correo.assert_called_once_with(destinatario="ana@example.invalid",
                                                         asunto="Borrador", cuerpo="Primera versión")
    n.terminal._ejecutar_real.assert_not_called()
    assert n.confirmaciones_para_isla() == (sistema,)
    n._h_confirmar("confirmar", "confirmar")
    accion.assert_called_once_with()
    assert not n.confirmaciones_para_isla()


@pytest.mark.parametrize("aceptar", [False, True])
def test_una_decision_antigua_no_afecta_a_un_reemplazo_identico(pendientes, aceptar):
    n, _ = pendientes
    anterior = n.confirmaciones_para_isla()[0]
    n.decidir_desde_isla(anterior, aceptar)
    n.comms.preparar_envio("correo", "ana@example.invalid", "Primera versión", "Borrador")
    nuevo = n.confirmaciones_para_isla()[0]
    assert anterior.detalle == nuevo.detalle and anterior.clave != nuevo.clave
    vaciar(n)
    assert nuevo in n.confirmaciones_para_isla()
    n.comms.google.enviar_correo.assert_not_called()


def test_caducidad_y_politica_se_revisan_al_salir_de_la_cola(pendientes):
    n, accion = pendientes
    _, terminal, sistema = n.confirmaciones_para_isla()
    n.decidir_desde_isla(sistema, True)
    n.decidir_desde_isla(terminal, True)
    n._confirmacion_pendiente["creado"] -= 100
    n.config.get = lambda categoria, clave: "estricto" if clave == "security_level" else 60
    vaciar(n)
    accion.assert_not_called()
    n.terminal._ejecutar_real.assert_not_called()
    assert any("estricto" in str(llamada) for llamada in n._responder.call_args_list)


@pytest.mark.parametrize("indice", [0, 1, 2])
def test_reemplazo_entre_revision_y_consumo_se_conserva(pendientes, monkeypatch, indice):
    n, accion = pendientes
    leer = n.confirmaciones_para_isla
    anterior = leer()[indice]
    def reemplazar():
        vistas = leer()
        if anterior.tipo == "envio":
            n.comms.preparar_envio("correo", "otro@example.invalid", "Otro texto")
        elif anterior.tipo == "terminal":
            n.terminal.ejecutar("date 10/02/2026")
        else:
            n._pedir_confirmacion("Otra acción", accion)
        return vistas
    monkeypatch.setattr(n, "confirmaciones_para_isla", reemplazar)
    n._resolver_revision(anterior, True)
    assert leer()[indice].clave != anterior.clave
    n.comms.google.enviar_correo.assert_not_called()
    n.terminal._ejecutar_real.assert_not_called()
    accion.assert_not_called()


@pytest.mark.parametrize("ventana", [True], indirect=True)
def test_revisar_plegar_descartar_y_caducar_en_la_misma_isla(ventana, monkeypatch):
    from disenos.isla.spotify import SpotifySession
    senales = Senales()
    monkeypatch.setattr(SpotifySession, "start", lambda self: None)
    ahora = time.time()
    primera = RevisionOrden(object(), "envio", "Correo", "Para: ana@example.invalid\n\nTexto de ejemplo", ahora+100)
    segunda = RevisionOrden(object(), "accion", "Acción de Kalix", "Acción de ejemplo", ahora+100)
    filas = [primera, segunda]
    ventana.neural.comando_signal = senales.comando
    ventana.neural.confirmaciones_para_isla = lambda: tuple(filas)
    decidir = ventana.neural.decidir_desde_isla = Mock(return_value=SimpleNamespace(identificador="prueba"))
    ventana.iniciar_isla()
    isla = ventana.isla
    isla.motion = False
    isla.tick_clock()
    assert not isla.opened
    isla.expand(True)
    isla.accesos_confirmacion[0].click()
    panel = isla.panel_confirmaciones
    assert panel.isVisible() and panel.detalle.toPlainText() == primera.detalle
    panel.lista.setCurrentIndex(1)
    isla.expand(False)
    isla.tick_clock()
    isla.expand(True)
    assert panel.detalle.toPlainText() == segunda.detalle
    panel.descartar.click()
    panel.confirmar.click()
    decidir.assert_called_once_with(segunda, False)
    assert not panel.confirmar.isEnabled()
    filas.pop()
    isla.tick_clock()
    senales.comando.emit("prueba", "", "terminado")
    assert panel.lista.currentIndex() == -1 and not panel.confirmar.isEnabled()
    panel.lista.setCurrentIndex(0)
    assert panel.confirmar.isEnabled() and panel.detalle.toPlainText() == primera.detalle
    filas.clear()
    isla.tick_clock()
    assert not panel.confirmar.isEnabled() and not panel.detalle.toPlainText()
    assert all(b.isHidden() for b in isla.accesos_confirmacion)


@pytest.mark.parametrize("ventana", [True], indirect=True)
def test_orden_escrita_y_boton_de_confirmacion_comparten_la_cola(ventana, pendientes, monkeypatch):
    from disenos.isla.spotify import SpotifySession
    monkeypatch.setattr(SpotifySession, "start", lambda self: None)
    n, _ = pendientes
    n._descartar_pendientes()
    senales = Senales()
    ventana.neural.comando_signal = n.comando_signal = senales.comando
    ventana.neural.procesar_comando_manual = n.procesar_comando_manual
    ventana.neural.confirmaciones_para_isla = n.confirmaciones_para_isla
    ventana.neural.decidir_desde_isla = n.decidir_desde_isla
    ventana.iniciar_isla()
    isla = ventana.isla
    isla.motion = False
    isla.expand(True)
    isla.entrada.setText("manda un correo a ana@example.invalid diciendo Prueba de la isla")
    isla.enviar()
    vaciar(n)
    isla.tick_clock()
    assert isla.seccion == "Conversación" and isla.accesos_confirmacion[1].isVisible()
    isla.accesos_confirmacion[1].click()
    assert "Prueba de la isla" in isla.panel_confirmaciones.detalle.toPlainText()
    isla.panel_confirmaciones.confirmar.click()
    n.comms.google.enviar_correo.assert_not_called()
    vaciar(n)
    n.comms.google.enviar_correo.assert_called_once_with(destinatario="ana@example.invalid",
                                                         asunto="Mensaje de KALIX", cuerpo="Prueba de la isla")
    assert not isla.panel_confirmaciones.confirmar.isEnabled()
    assert "atendida" in isla.panel_confirmaciones.estado.text()
