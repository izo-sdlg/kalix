"""Recorridos de Voz y gestos, preferencias, bitácora y Mimo dentro de la isla."""
import os
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import pytest
from PyQt6 import sip
from PyQt6.QtCore import Qt
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QFrame

from config_manager import ConfigManager
from kalix_bitacora import PanelBitacora, RegistroActividad
import kalix_paletas
from test_interfaz import app, config_aislada, ventana, panel  # noqa: F401


def test_panel_voz_controla_microfono_herramientas_y_guarda_eleccion(app, ventana):
    hud = ventana.overlay
    hud.show()
    app.processEvents()
    hud.fila_mic.pulsada.emit()
    assert ventana.neural.modo_silencio is True
    assert hud.fila_mic.icono.nombre == "silencio"
    hud.alternar_herramientas()
    app.processEvents()
    assert hud.fila_estudiante.isVisible()
    hud.fila_estudiante.pulsada.emit()
    assert ventana.neural.comandos == ["modo estudiante"]
    assert ConfigManager().get("Overlay", "herramientas_abiertas") is True
    hud.hide()


def test_hud_y_secciones_admiten_teclado(ventana, panel):
    QTest.keyClick(ventana.overlay.fila_captura, Qt.Key.Key_Return)
    assert "captura falsa" in ventana.terminal_text.toPlainText()
    QTest.keyClick(panel.botones_seccion[2], Qt.Key.Key_Space)
    assert panel.paginas.currentIndex() == 2


@pytest.mark.parametrize("paleta", ["nacar", "glaciar"])
def test_preferencias_usan_riel_vertical_y_estetica_obsidiana(app, panel, paleta):
    panel.paleta = kalix_paletas.obtener(paleta)
    panel._aplicar_estilo_panel()
    panel.show()
    app.processEvents()
    assert panel.findChildren(QFrame, "TarjetaAjustes")
    assert panel.riel.height() > panel.riel.width()
    assert panel.lbl_titulo_seccion.text() == "Apariencia"
    panel.hide()


def test_bitacora_filtra_sin_perder_eventos_y_escapa_texto(app):
    panel_b = PanelBitacora(kalix_paletas.obtener("nacar"))
    try:
        panel_b.registro.append("[USER]: Explica <b>este fragmento</b>")
        panel_b.registro.append("[KALIX]: Una respuesta con su fuente")
        panel_b.registro.append("[ERROR] Proveedor sin conexión")
        assert "<b>este fragmento</b>" in panel_b.registro.toPlainText()
        idx_avisos = next(i for i in range(panel_b.filtro.count())
                          if panel_b.filtro.tabData(i) == "avisos")
        panel_b.filtro.setCurrentIndex(idx_avisos)
        assert "sin conexión" in panel_b.registro.toPlainText()
        assert "Una respuesta" not in panel_b.registro.toPlainText()
        panel_b.busqueda.setText("AUSENTE")
        assert not panel_b.registro.toPlainText().strip()
        panel_b.busqueda.clear()
        panel_b.filtro.setCurrentIndex(0)
        panel_b.aplicar_paleta(kalix_paletas.obtener("glaciar"))
        assert "Una respuesta con su fuente" in panel_b.registro.toPlainText()
        assert len(panel_b.registro.entradas) == 3
        assert "3 de 3" in panel_b.contador.text()
    finally:
        sip.delete(panel_b)


def test_bitacora_exporta_sesion_completa_aunque_haya_filtro(app, tmp_path, monkeypatch):
    import kalix_bitacora
    panel_b = PanelBitacora(kalix_paletas.obtener("glaciar"))
    ruta = tmp_path / "sesión.txt"
    monkeypatch.setattr(kalix_bitacora.QFileDialog, "getSaveFileName", lambda *a, **k: (str(ruta), "Texto"))
    try:
        panel_b.registro.append("[USER]: Mi pregunta")
        panel_b.registro.append("[SISTEMA] Una comprobación")
        panel_b.busqueda.setText("pregunta")
        panel_b.exportar_sesion()
        texto = ruta.read_text(encoding="utf-8")
        assert "[USER]: Mi pregunta" in texto and "Una comprobación" in texto
    finally:
        sip.delete(panel_b)


def test_bitacora_no_mueve_lectura_si_se_pausa_seguimiento(app):
    registro = RegistroActividad(kalix_paletas.obtener("nacar"))
    registro.resize(520, 240)
    registro.show()
    try:
        for i in range(35):
            registro.append(f"[SISTEMA] Entrada número {i}")
        app.processEvents()
        registro.seguir = False
        registro.verticalScrollBar().setValue(0)
        registro.append("[KALIX]: Una entrada nueva")
        app.processEvents()
        assert registro.verticalScrollBar().value() == 0
        assert "Una entrada nueva" in registro.texto_exportable()
    finally:
        sip.delete(registro)


def test_mimo_en_isla_ejecuta_acciones_y_se_oculta(app, ventana, monkeypatch):
    from disenos.isla.spotify import SpotifySession
    monkeypatch.setattr(SpotifySession, "start", lambda self: None)
    ventana.iniciar_isla()
    isla = ventana.isla
    isla.motion = False
    isla.abrir("Mimo")
    app.processEvents()
    mimo = ventana.mascota
    assert mimo.barra.isVisible() and mimo.isVisible()
    mimo.barra.microfono.click()
    assert ventana.neural.modo_silencio is True
    assert mimo.barra.microfono.text() == "Activar micrófono"
    mimo.barra.ocultar.click()
    assert not mimo.isVisible() and not mimo.reloj.isActive()
    assert mimo.barra.mostrar.isVisible()
    mimo.barra.mostrar.click()
    assert mimo.isVisible()
    mimo.barra.abrir.click()
    assert isla.seccion in isla.ESPACIO


def test_mimo_tiene_gestos_espontaneos_y_reacciona_al_saludo(app, ventana):
    mimo = ventana.mascota
    mimo.barra.show()
    app.processEvents()
    mimo._proximo_gesto = time.monotonic() - 1
    QTest.qWait(60)
    assert mimo._turno_gesto > 0
    mimo.saludar()
    QTest.qWait(200)
    assert mimo._gesto == "saludo"
    assert mimo._pose()["ojos"] == "contentos"
    assert abs(mimo._pose()["brazo"]) > 10
    mimo.set_estado("hablando")
    assert mimo._pose()["ojos"] == "contentos"
    mimo.barra.hide()


def test_mimo_pausado_mantiene_controles_sin_animar(ventana):
    mimo = ventana.mascota
    mimo.barra.show()
    ventana.config.set("Mascota", "animada", False)
    mimo.aplicar_config()
    assert mimo.barra.isVisible() and not mimo.reloj.isActive()
    assert mimo._pose()["t"] == 0.5
    mimo.barra.hide()


def test_bitacora_clasifica_prefijos_kalix_con_modulo_como_kalix(app):
    registro = RegistroActividad(kalix_paletas.obtener("nacar"))
    try:
        modulos = (
            "Seguridad", "Red", "Terminal", "Portapapeles", "Gmail", "Mensajería",
            "Google", "Tareas", "DevAgent", "Visión", "OCR", "Calendar", "Drive",
            "Resumen Web", "Agente", "IoT", "Estudiante",
        )
        for modulo in modulos:
            linea = f"[KALIX ({modulo})]:\nResultado de prueba"
            assert RegistroActividad.clasificar(linea) == ("conversacion", "KALIX")
            registro.append(linea)
            assert registro.entradas[-1]["rol"] == "KALIX"
            assert registro.entradas[-1]["texto"] == "Resultado de prueba"
    finally:
        sip.delete(registro)
