"""Regresiones del aviso reutilizado mientras empieza a desvanecerse."""
import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PyQt6.QtWidgets")

from PyQt6 import sip  # noqa: E402
from PyQt6.QtTest import QTest  # noqa: E402
from PyQt6.QtWidgets import QApplication  # noqa: E402

from kalix_widgets import DynamicWidget  # noqa: E402


@pytest.fixture(scope="session")
def app():
    return QApplication.instance() or QApplication(sys.argv)


@pytest.fixture
def aviso(app):
    widget = DynamicWidget("Descarga", "Descargando...", duration_ms=0)
    widget.show()
    widget.anim.setCurrentTime(widget.anim.duration())
    widget._crecer.setCurrentTime(widget._crecer.duration())
    app.processEvents()
    yield widget
    if not sip.isdeleted(widget):
        widget.deleteLater()
        app.processEvents()


def test_actualizar_durante_fade_recupera_aviso_visible(aviso):
    aviso.actualizar_progreso(50)
    aviso.fade_out_and_close()
    aviso.anim.setCurrentTime(aviso.anim.duration() // 2)
    assert aviso.opacity_effect.opacity() < 1.0

    aviso.actualizar("Descarga completa", icon="✓", duration_ms=0)
    QTest.qWait(aviso.anim.duration() + 50)

    assert not sip.isdeleted(aviso)
    assert aviso.isVisible()
    assert aviso.opacity_effect.opacity() == pytest.approx(1.0)
    assert aviso.lbl_desc.text() == "Descarga completa"
    assert aviso.lbl_icon.text() == "✓"
    assert aviso.progress_bar.isHidden()


def test_aviso_reutilizado_respeta_nuevo_plazo_de_cierre(aviso):
    aviso.fade_out_and_close()
    aviso.anim.setCurrentTime(aviso.anim.duration() // 2)
    opacidad = aviso.opacity_effect.opacity()
    aviso.actualizar("Resultado actualizado", duration_ms=80)

    assert not sip.isdeleted(aviso)
    assert aviso.opacity_effect.opacity() == pytest.approx(opacidad)
    QTest.qWait(310)
    assert sip.isdeleted(aviso)


def test_aviso_modo_isla_usa_estetica_obsidiana_y_transiciona_acento(app):
    aviso = DynamicWidget("Agente IA", "Trabajando en la tarea", "🤖", duration_ms=0, modo_isla=True)
    aviso.show()
    aviso.anim.setCurrentTime(aviso.anim.duration())
    aviso._crecer.setCurrentTime(aviso._crecer.duration())
    app.processEvents()
    try:
        assert aviso._acento_hex == "#e69f45"
        assert aviso.badge_vivo is not None and not aviso.badge_vivo.isHidden()
        assert aviso.btn_cerrar is not None

        aviso.actualizar("Tarea completada.", icon="✅", duration_ms=5000)
        assert aviso._acento_hex == "#4fd18b"
        assert aviso.badge_vivo.isHidden()
        assert aviso.lbl_icon.text() == "✅"

        aviso.actualizar("Error: tiempo agotado", icon="❌", duration_ms=5000)
        assert aviso._acento_hex == "#e06c75"
    finally:
        if not sip.isdeleted(aviso):
            aviso.deleteLater()
            app.processEvents()


def test_aviso_eliminado_no_resucita_tras_delete_later(app):
    aviso = DynamicWidget("Descarga", "Descargando...", duration_ms=0)
    aviso.show()
    aviso.fade_out_and_close()
    aviso._al_terminar_animacion()
    assert aviso._eliminando is True
    assert aviso.actualizar("No debería resucitar", duration_ms=5000) is False
    assert aviso._cerrando is True
    assert aviso.isHidden()
    QTest.qWait(30)
    app.processEvents()
    assert sip.isdeleted(aviso)
