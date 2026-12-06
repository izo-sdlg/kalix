"""Puntero, clic y pestañas combinados y cortes de permiso sin hardware."""
import math
import time
import threading
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from gestos_engine import InterpreteDeGestos, LLAVE
from gestos_puntero import PunteroRelativo, destino_en_pantallas
from tests.test_gestos import mano
from tests.test_prioridad_media_nucleo import modulo, nucleo  # noqa: F401


def observar(i, x, t, gesto="Pointing_Up", separacion=1.):
    return i.observar([mano(LLAVE, x=.1), mano(gesto, x=x, separacion=separacion)], t)


def test_el_filtrado_absorbe_temblor_pequeno_y_las_pausas_no_saltan():
    p = PunteroRelativo()
    assert p.observar((.5, .5), 0.) is None
    for n in range(1, 10):
        assert p.observar((.5 + .0009 * (-1) ** n, .5009), n / 15) == (0., 0.)
    assert p.observar((.9, .1), 2.) is None
    assert p.observar((.9, .1), 2.1) == (0., 0.)
    assert p.observar((math.nan, .2), 2.2) is None


def test_la_velocidad_depende_del_tiempo_y_no_de_los_fps():
    distancias = []
    for fps in (10, 15, 30):
        p = PunteroRelativo()
        p.observar((.4, .5), 0.)
        distancia = sum(p.observar((.65, .5), n / fps)[0] for n in range(1, fps * 2 + 1))
        distancias.append(distancia)
    assert max(distancias) - min(distancias) < .035


def test_el_indice_mueve_sin_cambiar_pestanas_y_el_pellizco_hace_un_clic():
    i = InterpreteDeGestos(exigir_candado=True, puntero_continuo=True)
    salida = []
    for n, x in enumerate((.4, .45, .5, .6, .7)):
        salida += observar(i, x, n / 15)
    assert not salida
    assert i.diagnostico["puntero"][0] > 0
    assert i.diagnostico["puntero"][1] == 0
    assert observar(i, .7, .4, gesto="None", separacion=.3) == ["gesto_clic"]
    assert i.diagnostico["puntero"] is None
    assert observar(i, .7, .5, gesto="None", separacion=.3) == []
    assert i.diagnostico["puntero"] is None


def test_puntero_pestanas_y_clic_en_una_sesion_sin_cambiar_modo():
    i = InterpreteDeGestos(exigir_candado=True, puntero_continuo=True)
    observar(i, .4, 0.)
    observar(i, .6, .1)
    assert i.diagnostico["puntero"][0] > 0
    salida = []
    for t, x in ((.2, .4), (.3, .55), (.4, .7)):
        salida += observar(i, x, t, "Open_Palm")
        assert i.diagnostico["puntero"] is None
    assert salida == ["gesto_pestana_siguiente"]
    assert observar(i, .7, .5, "None", .3) == []
    for t in (.6, .7, .8):
        assert observar(i, .7, t, "None") == []
    assert observar(i, .7, .9, "None", .3) == ["gesto_clic"]
    observar(i, .5, 1.)
    assert i.diagnostico["puntero"] is None
    assert observar(i, .6, 1.1) == []
    assert i.diagnostico["puntero"][0] > 0


@pytest.mark.parametrize("gesto,confianza,separacion", [
    ("Pointing_Up", .9, 1.), ("None", .9, 1.),
    ("Open_Palm", .2, 1.), ("Open_Palm", .9, .3)])
def test_mover_indice_pellizco_o_pose_debil_no_desliza(gesto, confianza, separacion):
    i = InterpreteDeGestos(exigir_candado=True, puntero_continuo=True)
    observar(i, .4, 0.)
    salida = []
    for n, x in enumerate((.4, .55, .7)):
        salida += i.observar([mano(LLAVE, x=.1), mano(gesto, confianza, separacion, x)], .1 + n / 15)
    assert not any(s.startswith("gesto_pestana_") for s in salida)


def test_retirar_la_llave_no_arrastra_un_deslizamiento_pendiente():
    i = InterpreteDeGestos(exigir_candado=True, puntero_continuo=True)
    observar(i, .4, 0.)
    observar(i, .4, .1, "Open_Palm")
    observar(i, .55, .2, "Open_Palm")
    assert i.observar([mano(LLAVE, x=.1)], .3) == []
    assert observar(i, .7, .4, "Open_Palm") == []
    assert observar(i, .7, .5, "Open_Palm") == []
    assert observar(i, .7, .6, "Open_Palm") == []


def test_movimiento_vertical_de_palma_no_cambia_pestana():
    i = InterpreteDeGestos(exigir_candado=True, puntero_continuo=True)
    observar(i, .4, 0.)
    salida = []
    for n, (x, dy) in enumerate(((.4, 0.), (.55, .08), (.7, .2))):
        actor = mano("Open_Palm", x=x)
        actor.puntos = [(px, py + dy) for px, py in actor.puntos]
        salida += i.observar([mano(LLAVE, x=.1), actor], .1 + n / 15)
    assert salida == []
    assert i.diagnostico["deslizamiento_estado"] == "movimiento_vertical"


@pytest.mark.parametrize("corte", [[], [mano(LLAVE, x=.1)],
                                  [mano("Closed_Fist", x=.1), mano(x=.7)]])
def test_perder_permiso_corta_y_reanudar_centra_sin_saltar(corte):
    i = InterpreteDeGestos(exigir_candado=True, puntero_continuo=True)
    observar(i, .4, 0.)
    observar(i, .6, .1)
    assert i.diagnostico["puntero"][0] > 0
    i.observar(corte, .2)
    assert i.diagnostico["puntero"] is None
    observar(i, .7, .3)
    assert i.diagnostico["puntero"] is None
    observar(i, .7, .4)
    assert i.diagnostico["puntero"] == (0., 0.)


def test_cambio_de_modo_borra_trazas_y_no_genera_clic_al_entrar_cerrado():
    i = InterpreteDeGestos(exigir_candado=True, puntero_continuo=True)
    observar(i, .4, 0.)
    observar(i, .6, .1)
    i.cambiar_modo_puntero(False)
    assert observar(i, .6, .2, separacion=.3) == []
    salida = []
    for n, x in enumerate((.6, .65, .9)):
        salida += observar(i, x, .3 + n * .1)
        assert i.diagnostico["puntero"] is None
    assert salida == ["gesto_pestana_siguiente"]
    i.cambiar_modo_puntero(True)
    assert observar(i, .9, .6) == []
    assert i.diagnostico["puntero"] is None


@pytest.mark.parametrize("pose,intencion", [("Closed_Fist", "gesto_parar"),
                                            ("Victory", "gesto_colocar_ventana")])
def test_puno_y_victoria_conservan_accion_y_frenan_el_cursor(pose, intencion):
    i = InterpreteDeGestos(exigir_candado=True, puntero_continuo=True)
    observar(i, .4, 0.)
    salida = []
    for n in range(3):
        salida += observar(i, .7, .1 + n / 15, pose)
        assert i.diagnostico["puntero"] is None
    assert salida == [intencion]


def test_escritorio_con_monitor_izquierdo_y_huecos():
    pantallas = [(-1920, 2, 1920, 1080), (0, 0, 1920, 1080)]
    assert destino_en_pantallas((10, 500), (-.1, 0.), pantallas) == pytest.approx((-374, 500))
    assert destino_en_pantallas((-1900, 500), (-1., 0.), pantallas) == (-1920, 500)
    assert destino_en_pantallas((-500, 2), (0., -1.), pantallas) == (-500, 2)


@pytest.mark.parametrize("corte", ["ninguno", "apagado", "sesion", "llave", "pellizco", "antiguo", "modo", "revision"])
def test_la_cola_qt_solo_mueve_con_permiso_vigente(nucleo, monkeypatch, corte):
    from PyQt6.QtCore import QPoint, QRect
    from PyQt6.QtGui import QCursor, QGuiApplication
    cursor = Mock()
    monkeypatch.setattr(QCursor, "setPos", cursor)
    monkeypatch.setattr(QCursor, "pos", lambda: QPoint(10, 500))
    monkeypatch.setattr(QGuiApplication, "screens", lambda: [
        SimpleNamespace(geometry=lambda: QRect(-1920, 0, 3840, 1080))])
    nucleo.gestos_activos = corte != "apagado"
    nucleo._sesion_gestos = 3
    nucleo._puntero_gestos_activo = corte != "modo"
    estado = {"habilitado": corte != "llave", "puntero": None if corte == "pellizco" else (-.1, 0.)}
    nucleo.bucle_gestos = SimpleNamespace(interprete=SimpleNamespace(diagnostico=estado),
                                         _revision_modo=1 if corte == "revision" else 0)
    t = time.perf_counter() - (1 if corte == "antiguo" else 0)
    nucleo._mover_puntero_gestos(((-.1, 0.), t, 0), 2 if corte == "sesion" else 3)
    if corte == "ninguno":
        cursor.assert_called_once_with(-374, 500)
    else:
        cursor.assert_not_called()


@pytest.mark.parametrize("callback_roto", [False, True])
def test_el_bucle_envia_desplazamientos_y_suelta_la_camara(callback_roto):
    from gestos_camara import BucleDeGestos
    from tests.test_gestos_camara import CamaraFalsa, DetectorFalso
    evento = threading.Event()
    muestras = []

    class Detector(DetectorFalso):
        def recognize_for_video(self, imagen, ms):
            self.llamadas += 1
            manos = [mano(LLAVE, x=.1), mano("Pointing_Up", x=.4 if self.llamadas == 1 else .6)]
            return SimpleNamespace(
                hand_landmarks=[[SimpleNamespace(x=x, y=y) for x, y in m.puntos] for m in manos],
                gestures=[[SimpleNamespace(category_name=m.gesto, score=m.confianza)] for m in manos])

    def recibir(delta, t, revision):
        muestras.append((delta, t, revision))
        if delta[0] > 0:
            evento.set()
        if callback_roto:
            raise RuntimeError("Receptor no disponible")

    detector = Detector()
    b = BucleDeGestos(CamaraFalsa(), lambda i: None, fps=60,
                      interprete=InterpreteDeGestos(exigir_candado=True, puntero_continuo=True),
                      crear_detector=lambda: detector, al_puntero=recibir)
    b._a_imagen = lambda marco: marco
    try:
        b.arrancar()
        assert evento.wait(2.)
        assert b.activo and b.error is None
    finally:
        b.parar()
    assert any(muestra[0][0] > 0 for muestra in muestras)
    assert muestras[0][2] == 0
    assert not b.activo
    assert detector.cerrado
    assert b.camara.bajas == ["gestos"]


def test_la_solicitud_de_modo_antes_de_inferir_tambien_se_aplica():
    from gestos_camara import BucleDeGestos
    from tests.test_gestos_camara import CamaraFalsa, DetectorFalso
    b = BucleDeGestos(CamaraFalsa(), lambda i: None, crear_detector=DetectorFalso,
                      interprete=InterpreteDeGestos(puntero_continuo=True))
    b._a_imagen = lambda marco: marco
    b.cambiar_modo_puntero(False)
    try:
        b.arrancar()
        assert not b.interprete.puntero_continuo
    finally:
        b.parar()
