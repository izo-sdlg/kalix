"""Regresiones de la vista previa. Se ejecutan sin abrir el asistente."""
import os
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PyQt6.QtCore import QEvent, QMimeData, QObject, QPoint, QPointF, QRect, QSettings, Qt, QTimer, QUrl, pyqtSignal
from PyQt6.QtGui import QDropEvent, QMouseEvent
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication, QSlider
from disenos.isla.isla import Island, Preferences, STATES
from disenos.isla.audio_apps import dance_strength, peak_level


@pytest.fixture
def island():
    app = QApplication.instance() or QApplication([])
    ui = Island()
    ui.show()
    app.processEvents()
    yield ui
    ui.close()
    ui.deleteLater()
    app.processEvents()


def test_fold_and_open(island):
    small = island.geometry()
    QTest.mouseClick(island, Qt.MouseButton.LeftButton, pos=island.rect().center())
    QTest.qWait(island.animation.duration() + 50)
    assert island.body.isVisible()
    assert abs(island.geometry().center().x() - small.center().x()) <= 1
    assert island.y() == small.y()
    island.fold.click()
    QTest.qWait(island.animation.duration() + 50)
    assert island.geometry() == small and island.body.isHidden()


@pytest.mark.parametrize("opened", [False, True])
@pytest.mark.parametrize("motion", [False, True])
def test_drag_to_other_screen_keeps_view_and_anchors_at_top(island, monkeypatch, opened, motion):
    class Screen(QObject):
        availableGeometryChanged = pyqtSignal(QRect)

        def availableGeometry(self):
            return QRect(-1280, 24, 1280, 850)

    principal = island.anchor_screen
    destino = Screen()
    monkeypatch.setattr(QApplication, "screenAt", lambda point: destino if point.x() < 0 else principal)
    island.motion = False
    island.expand(opened)
    island.motion = motion
    zona = island.body.layout().itemAt(0).layout().itemAt(2).widget() if opened else island
    inicio = zona.mapToGlobal(zona.rect().center())
    final = QPoint(-250, 400)
    boton = Qt.MouseButton.LeftButton
    sin_boton = Qt.MouseButton.NoButton
    sin_modificador = Qt.KeyboardModifier.NoModifier

    def enviar(tipo, punto, cambio, sostenidos):
        QApplication.sendEvent(zona, QMouseEvent(tipo, QPointF(zona.mapFromGlobal(punto)),
                                                  QPointF(punto), cambio, sostenidos, sin_modificador))

    origen = island.pos()
    enviar(QEvent.Type.MouseButtonPress, inicio, boton, boton)
    enviar(QEvent.Type.MouseMove, inicio + QPoint(1, 0), sin_boton, boton)
    assert island.pos() == origen
    enviar(QEvent.Type.MouseMove, final, sin_boton, boton)
    assert not island.body.isVisible()
    if motion:
        QTest.qWait(165)
        assert island._mirada_arrastre.x() < 0 < island._mirada_arrastre.y()
        enviar(QEvent.Type.MouseMove, final - QPoint(-60, 40), sin_boton, boton)
        QTest.qWait(75)
        assert island._mirada_arrastre.y() < 0 < island._mirada_arrastre.x()
        enviar(QEvent.Type.MouseMove, final, sin_boton, boton)
    diametro = island.DIAMETRO_ARRASTRE
    assert island.size().width() == island.size().height() == diametro
    assert island.pos() == final - QPoint(diametro // 2, diametro // 2)
    enviar(QEvent.Type.MouseButtonRelease, final, boton, sin_boton)
    if motion:
        assert island._aterrizando
        QTest.qWait(240)
        assert not island._aterrizando
    assert island.opened == opened
    assert island.anchor_screen is destino
    assert island.geometry().top() == destino.availableGeometry().top()
    assert abs(island.geometry().center().x() - destino.availableGeometry().center().x()) <= 1
    island._cambio_principal(principal)
    assert island.anchor_screen is destino
    island._pantalla_retirada(destino)
    assert island.anchor_screen is principal


def test_music_focus_and_navigation(island):
    island.motion = False
    island.expand(True)
    island.cards["Spotify"].click()
    island.action_buttons[1].click()
    island.action_buttons[2].click()
    assert island.playing and island.music_player.title.text() == "Luz oblicua"
    island.nav["Inicio"].click()
    island.cards["Enfoque"].click()
    island.action_buttons[0].click()
    assert island.deadline
    island.deadline = time.monotonic() - 1
    island.tick_clock()
    assert island.remaining == 0 and island.notice
    island.action_buttons[1].click()
    assert island.detail_text.text() == "25:00"


def test_inicio_permite_controlar_enfoque_sin_salir_de_las_tarjetas(island):
    island.motion = False
    island.expand(True)
    inicio = island.pages.currentWidget()
    enfoque = island.cards["Enfoque"]
    enfoque.timer_button.click()
    assert island.deadline is not None
    assert island.pages.currentWidget() is inicio
    assert enfoque.timer_button.accessibleName() == "Pausar enfoque"
    enfoque.timer_button.click()
    assert island.deadline is None
    assert island.pages.currentWidget() is inicio
    enfoque.click()
    assert island.current_detail == "Enfoque"


@pytest.mark.parametrize("quiet", [False, True])
def test_task_finishes_while_folded(island, quiet):
    island.motion = False
    island.quiet = quiet
    island.expand(True)
    island.cards["Actividad"].click()
    island.action_buttons[1].click()
    assert not island.opened and island.task_demo.isActive()
    island.task_demo.start(10)
    QTest.qWait(70)
    assert island.state == STATES.index("Listo")
    assert island.width() == (102 if quiet else 240)
    island.notice_until = 0
    island.tick_clock()
    assert island.width() == 102


def test_desktop_widgets_and_drop(island, tmp_path):
    island.motion = False
    name = "inexistente.txt"
    mime = QMimeData()
    mime.setUrls([QUrl.fromLocalFile(str(tmp_path / name))])
    event = QDropEvent(QPointF(30, 10), Qt.DropAction.CopyAction, mime,
                       Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
    island.dropEvent(event)
    assert event.isAccepted() and island.opened and island.current_detail == "Archivos"
    assert island.file_names == [name]
    island.action_buttons[1].click()
    assert not island.file_names
    for key in ("Bandeja", "Copiados"):
        island.nav["Escritorio"].click()
        island.cards[key].click()
        island.action_buttons[0].click()
    assert not island.mail_unread and island.clip == 1
    island.nav["Sistema"].click()
    island.cards["Equipo"].click()
    assert "18 %" in island.detail_text.text()
    island.nav["Sistema"].click()
    island.cards["Volumen"].click()
    island.details.findChild(QSlider).setValue(12)
    assert island.volume == 12
    island.nav["Sistema"].click()
    island.cards["Modo juego"].click()
    island.action_buttons[0].click()
    assert island.quiet


@pytest.mark.parametrize("apply", [False, True])
def test_preferences_are_session_only(island, apply):
    def edit():
        dialog = QApplication.activeModalWidget()
        assert isinstance(dialog, Preferences)
        dialog.motion.setChecked(False)
        dialog.device.setCurrentIndex(1)
        dialog.quiet.setChecked(True)
        dialog.accept() if apply else dialog.reject()

    QTimer.singleShot(0, edit)
    island.preferences()
    assert island.motion != apply
    assert island.quiet == apply and island.device == int(apply)


def test_peak_combines_sessions_and_ignores_muted():
    from types import SimpleNamespace

    meters = [(SimpleNamespace(GetPeakValue=lambda p=p: p),
               SimpleNamespace(GetMute=lambda muted=muted: muted))
              for p, muted in ((.3, False), (.8, True), (.45, False))]
    assert peak_level(meters) == .45
    assert dance_strength(.002) == 0
    assert 0 < dance_strength(.2) < dance_strength(.85) <= 1


def test_audio_selection_preview_cancel_and_reopen(app_for_audio, tmp_path, monkeypatch):
    class Meter(QObject):
        catalog = pyqtSignal(object, str)
        sample = pyqtSignal(str, float, str)

        def observe(self, source, discover=False):
            self.request = (source, discover)

        def shutdown(self):
            self.observe("")

    from disenos.isla import isla
    monkeypatch.setattr(isla, "AudioMonitor", Meter)
    path = str(tmp_path / "preferencias.ini")
    ui = Island(QSettings(path, QSettings.Format.IniFormat))

    def edit(source, save):
        dialog = app_for_audio.activeModalWidget()
        ui.audio.catalog.emit(["music.exe", "otro.exe"], "")
        dialog.apps.setCurrentIndex(dialog.apps.findData(source))
        ui.audio.sample.emit(source, .35, "Sonando")
        assert dialog.signal.status == "Sonando" and dialog.signal.level > 0
        if save:
            dialog.accept()
        else:
            dialog.reject()

    try:
        QTimer.singleShot(0, lambda: edit("music.exe", True))
        ui.preferences()
        ui.audio.sample.emit("otro.exe", .8, "Sonando")
        assert not ui.dance.isActive()
        ui.audio.sample.emit("music.exe", .35, "Sonando")
        QTest.qWait(100)
        assert ui.level > 0
        QTimer.singleShot(0, lambda: edit("otro.exe", False))
        ui.preferences()
        assert ui.audio.request == ("music.exe", False)
        assert ui.audio_source == "music.exe"
    finally:
        ui.close()
    reopened = Island(QSettings(path, QSettings.Format.IniFormat))
    try:
        assert reopened.audio.request == ("music.exe", False)
        QTimer.singleShot(0, lambda: app_for_audio.activeModalWidget().accept())
        reopened.preferences()
        assert reopened.audio_source == "music.exe"
    finally:
        reopened.close()


@pytest.fixture
def app_for_audio():
    return QApplication.instance() or QApplication([])


def test_tarjeta_y_reproductor_comparten_sesion_y_controles(island):
    from unittest.mock import Mock
    from disenos.isla.spotify import Track
    island.media = Mock()
    session = Track("Tema real", "Artista", "Spotify.exe", True, 20, 100,
                    previous=False, toggle=True, next=True)
    island.receive_spotify(session, "")
    card = island.cards["Spotify"]
    assert card.title == "Tema real" and card.toggle.accessibleName() == "Pausar"
    card.toggle.click()
    island.media.control.assert_called_once_with("Spotify.exe", "pause")
    card.click()
    assert island.pages.currentWidget() is island.music_player
    assert island.music_player.title.text() == card.title
    assert not island.music_player.buttons[0].isEnabled()
    island.music_player.buttons[2].click()
    island.media.control.assert_called_with("Spotify.exe", "skip_next")
    island.receive_spotify(None, "Abre Spotify")
    assert "Demo" in card.source and card.title == "Mar de fondo"
