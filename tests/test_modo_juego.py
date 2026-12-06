"""Detección de juegos y política de avisos con cambios de foco simulados."""
from unittest.mock import Mock

import pytest
from PyQt6.QtCore import QSettings
from PyQt6.QtWidgets import QFileDialog

from disenos.isla import juegos
from disenos.isla.isla import Island
from test_interfaz import app, config_aislada, ventana  # noqa: F401


def test_detector_distingue_pantalla_exclusiva_y_ruta_completa(monkeypatch):
    monkeypatch.setattr(juegos.sys, "platform", "win32")
    pantalla = Mock(return_value=False)
    proceso = Mock(return_value=r"D:\Otros\Rally.exe")
    monkeypatch.setattr(juegos, "_pantalla_exclusiva", pantalla)
    monkeypatch.setattr(juegos, "_ejecutable_activo", proceso)
    elegidos = ["D:/Juegos/Rally.exe"]
    assert juegos.detectar_juego(elegidos) == ""
    proceso.return_value = r"d:\juegos\rally.exe"
    assert juegos.detectar_juego(elegidos) == "rally.exe"
    proceso.return_value = r"C:\Emuladores\RetroArch.exe"
    assert juegos.detectar_juego([]) == "RetroArch"
    pantalla.return_value = True
    proceso.reset_mock()
    assert "Direct3D" in juegos.detectar_juego([])
    proceso.assert_not_called()
    pantalla.return_value = False
    proceso.side_effect = PermissionError()
    assert juegos.detectar_juego(elegidos) is None


@pytest.mark.parametrize("ventana", [True], indirect=True)
def test_modo_juego_reacciona_al_foco_plegado_y_respeta_el_modo_manual(ventana, monkeypatch):
    from disenos.isla.spotify import SpotifySession
    monkeypatch.setattr(SpotifySession, "start", lambda self: None)
    detectar = Mock(return_value="")
    monkeypatch.setattr(juegos, "detectar_juego", detectar)
    ventana.iniciar_isla()
    isla = ventana.isla
    isla.motion = False
    isla.expand(False)
    isla.notify("Primero")
    assert isla.notice == "Primero"
    detectar.return_value = "RetroArch"
    isla.tick_clock()
    assert isla.quiet and not isla.notice and isla.width() == 102
    isla.receive_activity("", [], [], ("Listo", "De prueba"), "Terminado")
    assert not isla.opened and not isla.notice and isla.activity_summary == "Listo"
    detectar.return_value = ""
    isla.notify("De vuelta")
    assert isla.notice == "De vuelta"
    isla.expand(True)
    isla.nav["Sistema"].click()
    isla.cards["Modo juego"].click()
    assert "Sin juego" in isla.detail_text.text()
    detectar.return_value = "Rally.exe"
    isla.tick_clock()
    assert "Rally.exe" in isla.detail_text.text() and isla.cards["Modo juego"].value == "Activo"
    for modo, silencio in (("manual", True), ("off", False)):
        selector = isla.selector_juego
        selector.setCurrentIndex(selector.findData(modo))
        selector.activated.emit(selector.currentIndex())
        detectar.reset_mock()
        isla.tick_clock()
        isla.notify("Otro aviso")
        detectar.assert_not_called()
        assert isla.quiet is silencio
        assert isla.settings.value("actividad/politica_juego") == modo

    def ajustes():
        isla.preferences()
        isla.edicion.nav.setCurrentRow(2)
        return isla.edicion.juego

    panel = ajustes()
    panel.modo.setCurrentIndex(panel.modo.findData("auto"))
    monkeypatch.setattr(QFileDialog, "getOpenFileNames", lambda *args: (["D:/Juegos/Rally.exe"], ""))
    panel.anadir.click()
    isla.edicion.reject()
    assert isla.modo_juego == "off" and not isla.juegos_elegidos
    panel = ajustes()
    panel.modo.setCurrentIndex(panel.modo.findData("auto"))
    panel.anadir.click()
    panel.anadir.click()
    assert panel.lista.count() == 1
    isla.edicion.accept()
    assert isla.quiet and isla.modo_juego == "auto"
    detectar.assert_called_with(["D:/Juegos/Rally.exe"])
    panel = ajustes()
    panel.quitar.click()
    isla.edicion.accept()
    assert not isla.juegos_elegidos and isla.settings.value("actividad/ejecutables_juego", type=list) == []


@pytest.mark.parametrize("anterior,modo", [(True, "manual"), (False, "off")])
def test_preferencia_anterior_y_reapertura(app, tmp_path, monkeypatch, anterior, modo):
    detectar = Mock(return_value="RetroArch")
    monkeypatch.setattr(juegos, "detectar_juego", detectar)
    ajustes = QSettings(str(tmp_path / "isla.ini"), QSettings.Format.IniFormat)
    ajustes.setValue("actividad/modo_juego", anterior)
    isla = Island(ajustes, connected=True)
    assert isla.modo_juego == modo and isla.quiet == anterior
    detectar.assert_not_called()
    isla.close()
    ajustes.setValue("actividad/politica_juego", "auto")
    ajustes.setValue("actividad/ejecutables_juego", ["D:/Juegos/Rally.exe"])
    isla = Island(ajustes, connected=True)
    try:
        assert isla.modo_juego == "auto" and isla.quiet
        detectar.assert_called_with(["D:/Juegos/Rally.exe"])
        detectar.return_value = None
        isla.notify("Aviso")
        assert isla.notice == "Aviso" and not isla.quiet
    finally:
        isla.close()
