"""Reacciones de la isla con inactividad de Windows simulada."""
from unittest.mock import Mock

import pytest
from PyQt6.QtCore import QAbstractAnimation, QPoint, Qt
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QPushButton

from disenos.isla import isla as base
from disenos.isla.expresiones import SEGUNDOS_SIESTA
from disenos.isla.spotify import Track
from test_interfaz import app, config_aislada, ventana
from test_isla_preview import island

pytestmark = pytest.mark.usefixtures("app")


def reposar(isla):
    isla.reposo_desde -= SEGUNDOS_SIESTA + 1
    isla.tick_clock()


def test_ultima_orden_no_deja_ojos_cerrados_y_regreso_abre_sin_microfono(island, monkeypatch):
    reloj = Mock(return_value=0)
    monkeypatch.setattr(base, "inactividad_sesion", reloj)
    island.receive_activity("reposo", [], [], ("Listo", "Orden terminada"), "Terminado")
    assert island.estado_ojos() == base.STATES.index("Listo")
    island.notice_until = 0
    island.tick_clock()
    assert island.activity_summary == "Listo"
    assert island.estado_ojos() == base.STATES.index("En reposo")
    reloj.return_value = 90
    reposar(island)
    assert island.reaccion.nombre == "siesta"
    reloj.return_value = .05
    island.tick_clock()
    assert island.reaccion.nombre == "regreso"
    island.reaccion.setCurrentTime(island.reaccion.duration())
    assert not island.reaccion.nombre
    assert island.estado_ojos() == base.STATES.index("En reposo")
    island.receive_spotify(Track("Ejemplo", "Artista", playing=True), "")
    assert island.estado_ojos() == base.STATES.index("En reposo")
    island.receive_activity("escuchando", [], [], ("Listo", "Orden terminada"))
    assert island.estado_ojos() == base.STATES.index("Escuchando")


def test_mirada_despierta_y_siesta_son_visualmente_distintas(island):
    from PyQt6.QtCore import QPointF
    from PyQt6.QtGui import QImage, QPainter

    island.receive_activity("reposo", [], [], ("Listo", "Orden terminada"))

    def alto_ojos():
        imagen = QImage(60, 40, QImage.Format.Format_ARGB32)
        imagen.fill(Qt.GlobalColor.black)
        pintor = QPainter(imagen)
        base.eyes(pintor, QPointF(30, 20), island.estado_ojos(), reaccion=island.reaccion)
        pintor.end()
        return sum(imagen.pixelColor(23, y).green() > 240 for y in range(40))

    despiertos = alto_ojos()
    island.reaccion.mostrar("siesta")
    island.reaccion.setCurrentTime(island.reaccion.duration())
    dormidos = alto_ojos()
    island.reaccion.mostrar("regreso")
    island.reaccion.setCurrentTime(island.reaccion.duration())
    assert despiertos >= 7 and dormidos <= 3
    assert alto_ojos() == despiertos


def test_siesta_y_regreso_con_el_microfono_disponible(island, monkeypatch):
    reloj = Mock(return_value=SEGUNDOS_SIESTA - .1)
    monkeypatch.setattr(base, "inactividad_sesion", reloj)
    island.receive_activity("escuchando", [], [], None)
    reposar(island)
    assert not island.reaccion.nombre
    reloj.return_value = SEGUNDOS_SIESTA
    island.tick_clock()
    assert island.reaccion.nombre == "siesta" and island.state == 1
    island.reaccion.setCurrentTime(island.reaccion.duration())
    assert island.reaccion.nombre == "siesta"
    assert island.reaccion.state() == QAbstractAnimation.State.Stopped
    island.tick_clock()
    assert island.reaccion.state() == QAbstractAnimation.State.Stopped
    reloj.return_value = .05
    island.tick_clock()
    assert island.reaccion.nombre == "regreso" and not island.opened
    island.reaccion.setCurrentTime(island.reaccion.duration())
    assert not island.reaccion.nombre and island.state == 1
    reloj.return_value = None
    reposar(island)
    assert not island.reaccion.nombre


def test_voz_trabajo_musica_y_avisos_tienen_prioridad(island, monkeypatch):
    monkeypatch.setattr(base, "inactividad_sesion", lambda: 300)
    reposar(island)
    island.receive_activity("escuchando", ["Borrador"], [], None)
    assert not island.reaccion.nombre
    reposar(island)
    assert not island.reaccion.nombre
    island.receive_activity("hablando", [], [], None)
    reposar(island)
    assert island.state == 3 and not island.reaccion.nombre
    island.receive_activity("reposo", [], [], None)
    reposar(island)
    assert island.reaccion.nombre == "siesta"
    island.receive_spotify(Track("Ejemplo", "Artista", playing=True), "")
    reposar(island)
    assert not island.reaccion.nombre
    island.receive_spotify(None, "")
    reposar(island)
    island.notify("Entrega lista")
    assert not island.reaccion.nombre and island.notice == "Entrega lista"
    island.notice = ""
    reposar(island)
    island.audio_source = "reproductor.exe"
    island.audio.request = (island.audio_source, False)
    island.on_audio(island.audio_source, .8, "")
    assert island.target_level > 0 and not island.reaccion.nombre


def test_previsualizar_y_reducir_movimiento(island, monkeypatch):
    reloj = Mock(return_value=300)
    monkeypatch.setattr(base, "inactividad_sesion", reloj)
    dialogo = base.Preferences(island)
    dialogo.show()
    dialogo.nav.setCurrentRow(0)
    botones = dialogo.prueba_ojos.findChildren(QPushButton)
    for b in botones:
        b.click()
        assert dialogo.appearance.reaccion.nombre == b.text().lower()
    dialogo.motion.setChecked(False)
    assert not dialogo.prueba_ojos.isEnabled() and not dialogo.appearance.reaccion.nombre
    assert not dialogo.appearance.pulse.isActive()
    island.finish_preferences(dialogo, dialogo.DialogCode.Accepted)
    reposar(island)
    reloj.assert_not_called()
    QTest.mouseClick(island, Qt.MouseButton.LeftButton, pos=island.rect().center())
    assert island.opened and not island.reaccion.nombre


@pytest.mark.parametrize("ventana", [True], indirect=True)
def test_toque_reabre_el_borrador_y_ocultar_detiene_los_ojos(ventana, monkeypatch):
    from disenos.isla.spotify import SpotifySession
    monkeypatch.setattr(SpotifySession, "start", lambda self: None)
    reloj = Mock(return_value=180)
    monkeypatch.setattr(base, "inactividad_sesion", reloj)
    ventana.iniciar_isla()
    isla = ventana.isla
    isla.motion = False
    isla.abrir("Contexto")
    ventana.espacio.contexto_texto.setPlainText("Conservar esta nota.")
    isla.expand(False)
    isla.motion = True
    reposar(isla)
    assert isla.reaccion.nombre == "siesta"
    QTest.mousePress(isla, Qt.MouseButton.LeftButton, pos=QPoint(20, 12))
    assert isla.reaccion.nombre == "toque" and isla.reaccion.lado == 1
    QTest.mouseRelease(isla, Qt.MouseButton.LeftButton, pos=QPoint(20, 12))
    assert isla.opened and isla.seccion == "Contexto"
    assert ventana.espacio.contexto_texto.toPlainText() == "Conservar esta nota."
    isla.hide()
    reloj.reset_mock()
    reposar(isla)
    assert not isla.reaccion.nombre and isla.reaccion.state() == QAbstractAnimation.State.Stopped
    reloj.assert_not_called()
