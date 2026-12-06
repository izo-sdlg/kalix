"""Recorridos de HUD, preferencias, bitácora y compañía de escritorio."""
import os
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import pytest
from PyQt6 import sip
from PyQt6.QtCore import QAbstractAnimation, QPoint, QPointF, Qt
from PyQt6.QtGui import QEnterEvent
from PyQt6.QtTest import QSignalSpy, QTest
from PyQt6.QtWidgets import QFrame

from config_manager import ConfigManager
from kalix_bitacora import PanelBitacora, RegistroActividad
import kalix_paletas
from test_interfaz import app, config_aislada, ventana, panel  # noqa: F401


def test_hud_plegado_sigue_controlando_microfono_y_guarda_eleccion(app, ventana):
    hud = ventana.overlay
    hud.show()
    app.processEvents()
    grande = hud.height()
    hud.alternar_compacto()
    app.processEvents()
    assert hud.height() < grande
    assert not hud.contenido.isVisible() and hud.btn_micro_compacto.isVisible()
    hud.btn_micro_compacto.click()
    assert ventana.neural.modo_silencio is True
    assert hud.btn_micro_compacto.nombre == "silencio"
    assert ConfigManager().get("Overlay", "compacto") is True
    hud.alternar_compacto()
    hud.alternar_herramientas()
    app.processEvents()
    assert hud.fila_estudiante.isVisible()
    hud.fila_estudiante.pulsada.emit()
    assert ventana.neural.comandos == ["modo estudiante"]
    assert ConfigManager().get("Overlay", "herramientas_abiertas") is True


def test_hud_y_secciones_admiten_teclado(ventana, panel):
    QTest.keyClick(ventana.overlay.fila_captura, Qt.Key.Key_Return)
    assert "captura falsa" in ventana.terminal_text.toPlainText()
    QTest.keyClick(panel.botones_seccion[2], Qt.Key.Key_Space)
    assert panel.paginas.currentIndex() == 2


@pytest.mark.parametrize("paleta", ["nacar", "glaciar"])
def test_preferencias_pintan_tarjetas_sin_gris_heredado(app, panel, paleta):
    panel.paleta = kalix_paletas.obtener(paleta)
    panel._aplicar_estilo_panel()
    panel.show()
    app.processEvents()
    tarjeta = panel.findChildren(QFrame, "TarjetaAjustes")[0]
    imagen = tarjeta.grab().toImage()
    assert imagen.pixelColor(QPoint(9, 60)).name() == panel.paleta["mate"]
    assert panel.riel.width() > panel.riel.height()
    assert panel.lbl_titulo_seccion.text() == "A tu manera."


def test_bitacora_filtra_sin_perder_eventos_y_escapa_texto(app):
    panel = PanelBitacora(kalix_paletas.obtener("nacar"))
    try:
        panel.registro.append("[USER]: Explica <b>este fragmento</b>")
        panel.registro.append("[KALIX]: Una respuesta con su fuente")
        panel.registro.append("[ERROR] Proveedor sin conexión")
        assert "<b>este fragmento</b>" in panel.registro.toPlainText()
        panel.filtro.setCurrentIndex(panel.filtro.findData("avisos"))
        assert "sin conexión" in panel.registro.toPlainText()
        assert "Una respuesta" not in panel.registro.toPlainText()
        panel.busqueda.setText("AUSENTE")
        assert not panel.registro.toPlainText().strip()
        panel.busqueda.clear()
        panel.filtro.setCurrentIndex(0)
        panel.aplicar_paleta(kalix_paletas.obtener("glaciar"))
        assert "Una respuesta con su fuente" in panel.registro.toPlainText()
        assert len(panel.registro.entradas) == 3
        assert "3 de 3" in panel.contador.text()
    finally:
        sip.delete(panel)


def test_bitacora_exporta_sesion_completa_aunque_haya_filtro(app, tmp_path, monkeypatch):
    import kalix_bitacora
    panel = PanelBitacora(kalix_paletas.obtener("glaciar"))
    ruta = tmp_path / "sesión.txt"
    monkeypatch.setattr(kalix_bitacora.QFileDialog, "getSaveFileName", lambda *a, **k: (str(ruta), "Texto"))
    try:
        panel.registro.append("[USER]: Mi pregunta")
        panel.registro.append("[SISTEMA] Una comprobación")
        panel.busqueda.setText("pregunta")
        panel.exportar_sesion()
        texto = ruta.read_text(encoding="utf-8")
        assert "[USER]: Mi pregunta" in texto and "Una comprobación" in texto
    finally:
        sip.delete(panel)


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


def test_bitacora_es_ancha_se_adapta_y_cierra_por_completo(app, ventana):
    def alternar_y_esperar():
        ventana.alternar_cajon()
        animacion = ventana._anim_cajon
        if animacion.state() == QAbstractAnimation.State.Running:
            assert QSignalSpy(animacion.stateChanged).wait(3000)
        assert animacion.state() == QAbstractAnimation.State.Stopped

    ventana.resize(1240, 820)
    ventana.show()
    alternar_y_esperar()
    assert ventana.cajon.width() >= 600
    assert ventana.cajon.isVisible()
    assert ventana.cajon.geometry().right() < ventana.central_widget.width()
    ventana.resize(900, 680)
    app.processEvents()
    assert ventana.cajon.geometry().right() < ventana.central_widget.width()
    alternar_y_esperar()
    assert not ventana.cajon.isVisible()


def test_mimo_muestra_opciones_al_acercarse_y_las_acciones_funcionan(app, ventana):
    mimo = ventana.mascota
    evento = QEnterEvent(QPointF(50, 65), QPointF(50, 65), QPointF(mimo.x() + 50, mimo.y() + 65))
    mimo.enterEvent(evento)
    QTest.qWait(220)
    assert mimo.barra.isVisible()
    assert mimo.barra.testAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
    assert mimo.barra.grab().toImage().pixelColor(5, mimo.barra.height() // 2).name() == mimo.paleta["lienzo"]
    mimo.barra.microfono.click()
    assert ventana.neural.modo_silencio is True
    assert mimo.barra.microfono.text() == "Activar micrófono"
    mimo.mostrar_opciones()
    mimo.barra.abrir.click()
    assert ventana.isVisible()
    mimo.mostrar_opciones()
    mimo.barra.ocultar.click()
    assert not mimo.isVisible() and not mimo.barra.isVisible()
    assert not mimo.reloj.isActive() and not mimo.reloj_abrir_opciones.isActive()


def test_mimo_conserva_animacion_y_posicion_despues_de_arrastrarlo(app, ventana):
    mimo = ventana.mascota
    inicio = mimo.pos()
    centro = mimo.rect().center()
    QTest.mousePress(mimo, Qt.MouseButton.LeftButton, pos=centro)
    assert mimo._arrastre is not None
    assert mimo._pose()["ojos"] == "sorpresa"
    QTest.mouseMove(mimo, centro + QPoint(-24, -12), delay=40)
    QTest.mouseRelease(mimo, Qt.MouseButton.LeftButton, pos=centro)
    app.processEvents()
    assert mimo._arrastre is None and mimo.reloj.isActive()
    assert mimo.pos() != inicio
    assert ConfigManager().get("Mascota", "posicion") == [mimo.x(), mimo.y()]
    foto = mimo.grab().toImage().createAlphaMask()
    QTest.qWait(160)
    assert foto != mimo.grab().toImage().createAlphaMask()


def test_mimo_tiene_gestos_espontaneos_y_reacciona_al_saludo(app, ventana):
    mimo = ventana.mascota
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


def test_mimo_pausado_sigue_ofreciendo_opciones_sin_animar(ventana):
    mimo = ventana.mascota
    ventana.config.set("Mascota", "animada", False)
    mimo.aplicar_config()
    mimo.mostrar_opciones()
    assert mimo.barra.isVisible() and not mimo.reloj.isActive()
    assert mimo._pose()["t"] == 0.5
