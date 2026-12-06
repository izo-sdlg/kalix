"""Comprueba la captura del diagnóstico con resultados simulados, sin webcam."""
from types import SimpleNamespace
from unittest.mock import Mock

import numpy as np
import pytest

from gestos_engine import LLAVE
from gestos_registro import cargar_toma, reproducir_toma
from herramientas import probar_gestos as sonda
from tests.test_gestos import mano


def resultado(manos):
    return SimpleNamespace(
        hand_landmarks=[[SimpleNamespace(x=x, y=y) for x, y in m.puntos] for m in manos],
        gestures=[[SimpleNamespace(category_name=m.gesto, score=m.confianza)] for m in manos],
        handedness=[])


def preparar(monkeypatch, secuencia):
    respuestas = iter(resultado(m) for m in secuencia)
    detector = Mock()
    cap = Mock()
    lecturas = iter([(True, np.zeros((480, 640, 3), dtype=np.uint8))] * len(secuencia)
                    + [(False, None)])
    cap.read.side_effect = lambda: next(lecturas)
    monkeypatch.setattr(sonda, "crear_detector", lambda **kw: (detector, lambda *a: next(respuestas), None))
    monkeypatch.setattr(sonda, "abrir_camara", lambda indice: cap)
    monkeypatch.setattr(sonda, "_a_imagen_mp", lambda marco: marco)
    reloj = iter(range(10000))
    monkeypatch.setattr(sonda, "time", SimpleNamespace(perf_counter=lambda: float(next(reloj)),
                                                     sleep=lambda *a: None))
    return cap, detector


def test_silencio_guarda_todos_los_fotogramas_y_la_actora_correcta(monkeypatch, tmp_path):
    llave = mano(LLAVE, x=.2)
    secuencia = [[llave], []] + [[llave, mano(x=.7)]] * 3 + [
                 [llave, mano(separacion=.2, x=.7)], []]
    cap, detector = preparar(monkeypatch, secuencia)
    ruta = tmp_path / "silencio.json"
    sonda.ejecutar_silencio(0, minutos=10, fps=1, con_candado=True, guardar=ruta)
    toma = cargar_toma(ruta)
    assert len(toma["fotogramas"]) == 5
    assert toma["fotogramas"][-1]["manos"] == []
    disparo = toma["resumen"]["disparos"][0]
    assert disparo["diagnostico"]["actor"] == 1
    assert disparo["gesto"] == "None"  # no el Open_Palm de la primera mano
    assert disparo["pellizco"] == pytest.approx(.2)
    assert toma["resumen"]["motivo_fin"] == "camara_sin_imagen"
    assert reproducir_toma(toma)["diferencias"] == []
    cap.release.assert_called_once()
    detector.close.assert_called_once()


@pytest.mark.parametrize("secuencia", [[], [[mano(LLAVE)]]])
def test_perder_imagen_en_preparacion_libera_todo(monkeypatch, secuencia):
    cap, detector = preparar(monkeypatch, secuencia)
    sonda.ejecutar_silencio(0, fps=1)
    cap.release.assert_called_once()
    detector.close.assert_called_once()


def test_no_ver_manos_agota_el_plazo_y_libera_camara(monkeypatch):
    cap, detector = preparar(monkeypatch, [[]] * 5)
    sonda.ejecutar_silencio(0, fps=1, espera_encuadre=1)
    cap.release.assert_called_once()
    detector.close.assert_called_once()


def test_aviso_deslizamiento_no_empieza_con_actora_en_final():
    reloj = sonda.InicioDeDeslizamiento(0., 8., .35)
    for t in (8., 9., 10.):
        reloj.actualizar(t, .75, True)
    assert reloj.t_medida is None
    for t in (10.1, 10.2, 10.3):
        reloj.actualizar(t, .35, True)
    assert reloj.t_medida == 10.3


def test_inicio_deslizamiento_exige_pareja_y_lecturas_consecutivas():
    reloj = sonda.InicioDeDeslizamiento(0., 8., .75)
    reloj.actualizar(8., .75, True)
    reloj.actualizar(8.1, .75, True)
    reloj.actualizar(8.2, .75, False)
    reloj.actualizar(8.3, .75, True)
    reloj.actualizar(8.4, None, True)
    reloj.actualizar(8.5, .75, True)
    reloj.actualizar(8.6, .75, True)
    assert reloj.t_medida is None
    reloj.actualizar(8.7, .75, True)
    assert reloj.t_medida == 8.7
    reloj.actualizar(9., None, False)
    assert reloj.t_medida == 8.7  # medir no pausa ni reinicia al perder seguimiento


def test_inicio_deslizamiento_respeta_preparacion_y_agota_espera():
    reloj = sonda.InicioDeDeslizamiento(0., 8., .35)
    for t in (1., 2., 3.):
        reloj.actualizar(t, .35, True)
    assert reloj.t_medida is None
    reloj.actualizar(8., .35, True)
    assert reloj.t_medida == 8.
    assert not reloj.agotado(100.)
    sin_pareja = sonda.InicioDeDeslizamiento(0., 8., .35)
    assert not sin_pareja.agotado(97.9)
    assert sin_pareja.agotado(98.)


def test_aviso_deslizamiento_espera_a_terminar_reposo():
    reloj = sonda.InicioDeDeslizamiento(0., 8., .35)
    for t in (8., 8.1, 8.2):
        reloj.actualizar(t, .35, True, disponible=False)
    assert reloj.t_medida is None
    for t in (8.3, 8.4, 8.5):
        reloj.actualizar(t, .35, True, disponible=True)
    assert reloj.t_medida == 8.5


def test_regreso_se_avisa_al_llegar_a_final_con_permiso_y_se_mide_completo():
    reloj = sonda.InicioDeDeslizamiento(0., 0., .35, final_x=.75)
    for t in (0., .1, .2):
        reloj.actualizar(t, .35, True)
    reloj.actualizar(.6, .75, False)
    assert reloj.t_regreso is None
    reloj.actualizar(1., .75, True)
    assert reloj.t_regreso == 1.
    reloj.actualizar(1.5, .35, True)
    assert reloj.t_regreso == 1.
    assert not reloj.terminado(3.3, 3.)  # no termina tres segundos desde INICIO
    assert reloj.terminado(4., 3.)


def test_regreso_sin_llegar_a_final_termina_sin_fabricar_aviso():
    reloj = sonda.InicioDeDeslizamiento(0., 0., .35, final_x=.75)
    for t in (0., .1, .2):
        reloj.actualizar(t, .35, True)
    reloj.actualizar(1., .6, True)
    assert reloj.t_regreso is None
    assert reloj.terminado(3.2, 3.)


def test_borrar_cuaderno_conserva_el_instante_del_reposo():
    i = sonda._InterpreteConCuaderno()
    for n, x in enumerate((.2, .3, .5)):
        i.observar([mano(x=x)], .1*n)
    assert i.ultimo_deslizamiento == .2
    i.cuaderno_en_blanco()
    assert i.emitido == []
    assert i.ultimo_deslizamiento == .2


def test_evento_al_llegar_a_final_no_se_cuenta_como_respuesta_al_aviso():
    reloj = sonda.InicioDeDeslizamiento(0., 0., .35, final_x=.75)
    for t in (0., .1, .2):
        reloj.actualizar(t, .35, True)
    assert reloj.fase(.1) == "vuelta"
    reloj.actualizar(.7, .75, True)
    assert reloj.fase(.6) == "medida"
    assert reloj.fase(.7) == "medida"
    assert reloj.fase(.8) == "regreso"
