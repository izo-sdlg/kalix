"""Diagnóstico del mismo motor que actúa; sin cámara ni entradas al escritorio."""
import json
import subprocess
import sys
from pathlib import Path

import pytest

from gestos_engine import InterpreteDeGestos, LLAVE
from gestos_registro import RegistroDeGestos, reproducir_toma
from tests.test_gestos import mano


def test_diagnostico_distingue_recorrido_reposo_y_permiso():
    i = InterpreteDeGestos(exigir_candado=True)
    llave = mano(LLAVE, x=.1)
    i.observar([llave, mano(x=.4)], 0.)
    assert i.diagnostico["deslizamiento_estado"] == "faltan_muestras"
    i.observar([llave, mano(x=.45)], .1)
    assert i.observar([llave, mano(x=.5)], .2) == []
    assert i.diagnostico["deslizamiento_estado"] == "recorrido_insuficiente"
    assert i.diagnostico["deslizamiento_avance"] == pytest.approx(.1)
    assert i.observar([llave, mano(x=.7)], .3) == ["gesto_pestana_siguiente"]
    assert i.diagnostico["deslizamiento_estado"] == "emitido"
    assert i.diagnostico["deslizamiento_avance"] == pytest.approx(.3)
    i.observar([llave, mano(x=.4)], .4)
    assert i.diagnostico["deslizamiento_estado"] == "reposo"
    assert i.diagnostico["deslizamiento_avance"] is None
    assert i.diagnostico["deslizamiento_reposo"] == pytest.approx(1.4)
    i.observar([llave], .5)
    assert i.diagnostico["deslizamiento_estado"] == "sin_permiso"
    assert i.diagnostico["deslizamiento_avance"] is None


def toma_con_contexto():
    i = InterpreteDeGestos(exigir_candado=True)
    registro = RegistroDeGestos(i)
    llave = mano(LLAVE, x=.1)
    for n, x in enumerate((.4, .45, .7)):
        manos = [llave, mano(x=x)]
        salida = i.observar(manos, .1*n)
        registro.anotar(manos, .1*n, salida, i.diagnostico,
                        contexto={"fase": "accion", "paso": 0})
    salida = i.observar([llave], .3)
    registro.anotar([llave], .3, salida, i.diagnostico,
                    contexto={"fase": "preparar", "paso": 1})
    return registro.datos


def test_informe_separa_pasos_y_no_infiere_intencion_del_usuario():
    informe = reproducir_toma(toma_con_contexto(), diagnosticar=True)
    assert informe["diferencias"] == []
    accion, preparar = informe["diagnostico_pasos"]
    assert accion["fotogramas"] == accion["con_dos_manos"] == accion["con_permiso"] == 3
    assert accion["avance_derecha_maximo"] == pytest.approx(.3)
    assert accion["avance_izquierda_maximo"] == 0
    assert [e["id"] for e in accion["intenciones"]] == ["gesto_pestana_siguiente"]
    assert preparar["con_permiso"] == 0
    assert preparar["estados_deslizamiento"] == {"sin_permiso": 1}
    assert preparar["intenciones"] == []


def test_diagnosticar_no_cambia_emisiones_ni_configuracion():
    toma = toma_con_contexto()
    normal = reproducir_toma(toma)
    diagnosticado = reproducir_toma(toma, diagnosticar=True)
    diagnosticado.pop("diagnostico_pasos")
    assert normal == diagnosticado


def test_cli_diagnostica_sin_dispositivos(tmp_path):
    ruta = tmp_path / "toma.json"
    ruta.write_text(json.dumps(toma_con_contexto()), encoding="utf-8")
    informe = tmp_path / "informe.json"
    script = Path(__file__).resolve().parents[1] / "herramientas/reproducir_gestos.py"
    resultado = subprocess.run([sys.executable, str(script), str(ruta), "--diagnosticar",
                                "--verificar", "--guardar", str(informe)],
                               capture_output=True, text=True)
    assert resultado.returncode == 0, resultado.stderr
    assert "permiso 3/3" in resultado.stdout
    assert json.loads(informe.read_text(encoding="utf-8"))["diagnostico_pasos"][1]["con_permiso"] == 0


def test_atajos_de_pestanas_con_foco_en_fixture(monkeypatch):
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from PyQt6.QtCore import Qt
    from PyQt6.QtTest import QTest
    from PyQt6.QtWidgets import QApplication, QTabWidget, QWidget

    app = QApplication.instance() or QApplication([])
    tabs = QTabWidget()
    tabs.addTab(QWidget(), "A")
    tabs.addTab(QWidget(), "B")
    tabs.addTab(QWidget(), "C")
    tabs.setCurrentIndex(1)
    tabs.show()
    tabs.setFocus()
    app.processEvents()
    try:
        QTest.keyClick(tabs, Qt.Key.Key_Tab, Qt.KeyboardModifier.ControlModifier)
        assert tabs.currentIndex() == 2
        QTest.keyClick(tabs, Qt.Key.Key_Tab,
                       Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.ShiftModifier)
        assert tabs.currentIndex() == 1
        QTest.keyClick(tabs, Qt.Key.Key_Tab,
                       Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.ShiftModifier)
        assert tabs.currentIndex() == 0
    finally:
        tabs.close()


def test_diagnostico_con_lectura_concurrente_no_falla_ni_muta():
    import threading
    from tests.test_gestos import mano

    i = InterpreteDeGestos(exigir_candado=False, puntero_continuo=True)
    errores = []
    parar = threading.Event()
    lector_activo = threading.Event()
    fotos = []

    def escritor():
        try:
            lector_activo.wait(timeout=2)
            for k in range(2000):
                m = mano(gesto="Pointing_Up", confianza=0.9)
                i.observar([m], k * 0.01)
        except Exception as exc:
            errores.append(exc)
        finally:
            parar.set()

    def lector():
        try:
            lector_activo.set()
            while not parar.is_set():
                d = i.diagnostico
                fotos.append(dict(d))
        except Exception as exc:
            errores.append(exc)

    h1 = threading.Thread(target=escritor)
    h2 = threading.Thread(target=lector)
    h2.start()
    h1.start()
    h1.join(timeout=5)
    h2.join(timeout=5)
    assert not errores
    assert fotos
