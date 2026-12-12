"""Pruebas de las animaciones visuales de IA (pensando / trabajando) en KALIX."""
import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PyQt6.QtWidgets import QApplication

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from kalix_espectro import EspectroWidget  # noqa: E402
from kalix_mascota import MascotaEscritorio  # noqa: E402
from kalix_overlay import KalixOverlay  # noqa: E402


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


def test_espectro_soporta_pensando_y_trabajando(app):
    w = EspectroWidget(forma="enjambre", tam=140)
    w.set_estado("pensando")
    assert w.estado == "pensando"
    assert w._colores()[0].name().lower() == "#5ec4a8"
    assert w._campo(0, 1.0) > 0.1

    w.set_estado("trabajando")
    assert w.estado == "trabajando"
    assert w._colores()[0].name().lower() == "#e69f45"
    assert len(w._ondas) >= 1
    assert w._campo(5, 2.0) > 0.15
    assert w.grab().width() == 140
    w.close()


def test_mimo_refleja_estados_ia_y_detalle(app, tmp_path):
    from config_manager import ConfigManager

    m = MascotaEscritorio(ConfigManager(tmp_path / "cfg.json"))
    m.set_estado("pensando")
    m.set_detalle_ia("Consultando IA")
    assert m.estado == "pensando"
    assert m.barra.pulso_mimo._texto == "PENSANDO"
    assert m.barra.estado.text() == "Consultando IA"

    m.set_estado("trabajando")
    m.set_detalle_ia("Creando archivo")
    assert m.estado == "trabajando"
    assert m.barra.pulso_mimo._texto == "TRABAJANDO"
    assert m.barra.estado.text() == "Creando archivo"
    pose = m._pose()
    assert pose["brazo"] != 0.0
    assert m.grab().width() > 0
    m.barra.close()


def test_overlay_refleja_pensando_y_trabajando(app):
    hud = KalixOverlay()
    hud.set_estado("pensando", "Resumiendo búsqueda")
    assert hud._estado_voz == "pensando"
    assert hud.pulso_hud._texto == "PENSANDO"
    assert hud.lbl_detalle.text() == "Resumiendo búsqueda"

    hud.set_estado("trabajando", "Ejecutando comando")
    assert hud._estado_voz == "trabajando"
    assert hud.pulso_hud._texto == "TRABAJANDO"
    assert hud.lbl_detalle.text() == "Ejecutando comando"
    hud.close()
