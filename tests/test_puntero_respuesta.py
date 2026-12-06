"""Respuesta del dedo, continuidad de postura y cadencia con detector lento."""
import statistics
import threading
import time

import pytest

from gestos_engine import InterpreteDeGestos, Mano, indice_apuntando
from gestos_puntero import PunteroRelativo
from tests.test_gestos import mano
from tests.test_gestos_camara import (
    CamaraFalsa, DetectorFalso, BucleDeGestos, esperar_hasta, resultado)


def indice(y=.2, gesto="Pointing_Up", confianza=.9, separacion=None):
    x = .7
    pts = [(x, .6)] * 21
    pts[5], pts[6], pts[8] = (x, .45), (x, .37), (x, y)
    pts[4] = (x + .08, .42) if separacion is None else (x + .15 * separacion, y)
    for base, articulacion, punta, dx in ((9, 10, 12, .03), (13, 14, 16, .06), (17, 18, 20, .09)):
        pts[base], pts[articulacion], pts[punta] = (x + dx, .45), (x + dx, .38), (x + dx, .52)
    return Mano(pts, gesto, confianza)


@pytest.mark.parametrize("fps", [10, 15, 30])
def test_subir_un_poco_el_dedo_mueve_en_el_primer_fotograma(fps):
    p = PunteroRelativo(.30)
    p.observar((.5, .5), 0.)
    salida = p.observar((.5, .49), 1 / fps)
    assert salida[0] == 0
    assert salida[1] * 1080 < -1
    # Al invertir el recorrido no debe seguir avanzando hacia arriba.
    assert p.observar((.5, .51), 2 / fps)[1] > 0


def test_detener_el_dedo_detiene_el_cursor_y_la_deriva_no_se_acumula():
    p = PunteroRelativo()
    p.observar((.5, .5), 0.)
    p.observar((.55, .45), .05)
    for n in range(2, 8):
        p.observar((.55, .45), n * .05)
    deriva = sum(sum(abs(v) for v in p.observar((.55, .45), n * .05)) for n in range(8, 100))
    assert deriva * 3840 < .01


def test_un_fotograma_de_pose_debil_no_reinicia_el_seguimiento():
    i = InterpreteDeGestos(exigir_candado=True, puntero_continuo=True)
    llave = mano("Open_Palm", x=.1)
    poses = [("Pointing_Up", .9), ("None", .1), ("Pointing_Up", .3), ("Pointing_Up", .9)]
    for n, (pose, confianza) in enumerate(poses):
        actor = indice(.2 - n * .01, pose, confianza)
        assert indice_apuntando(actor.puntos)
        assert i.observar([llave, actor], n / 15) == []
        if n > 0:
            assert i.diagnostico["puntero"][1] < 0


def test_no_exige_abrir_el_pulgar_como_para_un_clic_para_mover_el_indice():
    i = InterpreteDeGestos(exigir_candado=True, puntero_continuo=True)
    llave = mano("Open_Palm", x=.1)
    i.observar([llave, indice(separacion=.60)], 0.)
    i.observar([llave, indice(.18, separacion=.60)], .1)
    assert i.diagnostico["puntero"][1] < 0


def test_la_geometria_de_palma_o_v_no_sustituye_un_indice():
    assert not indice_apuntando(mano("Open_Palm").puntos)
    v = indice()
    ps = list(v.puntos)
    ps[9], ps[10], ps[12] = (.73, .45), (.73, .37), (.73, .2)
    assert not indice_apuntando(ps)


def test_el_tiempo_de_inferencia_no_se_suma_a_una_espera_completa():
    marcas = []
    terminado = threading.Event()

    class Lento(DetectorFalso):
        def recognize_for_video(self, imagen, ms):
            marcas.append(time.perf_counter())
            time.sleep(.03)
            if len(marcas) >= 9:
                terminado.set()
            return self.salida

    b = BucleDeGestos(CamaraFalsa(), lambda _: None, fps=20, crear_detector=Lento)
    b._a_imagen = lambda marco: marco
    try:
        b.arrancar()
        assert terminado.wait(3)
        assert statistics.median(b - a for a, b in zip(marcas, marcas[1:])) < .073
        assert b.rendimiento["inferencia_ms"] >= 25
    finally:
        b.parar()


def test_un_fotograma_repetido_no_se_cuenta_varias_veces():
    class ConSello(CamaraFalsa):
        sello = time.perf_counter()

        def ultimo_fotograma_con_sello(self, **kwargs):
            return self.marco, self.sello

    camara, detector = ConSello(), DetectorFalso()
    b = BucleDeGestos(camara, lambda _: None, fps=60, crear_detector=lambda: detector)
    b._a_imagen = lambda marco: marco
    try:
        b.arrancar()
        time.sleep(.08)
        assert detector.llamadas == 1
        camara.sello = time.perf_counter()
        assert esperar_hasta(lambda: detector.llamadas == 2)
    finally:
        b.parar()


def test_perder_fotogramas_retiro_el_permiso_de_accion():
    detector = DetectorFalso(resultado([
        ("Open_Palm", .9, "Left", .1), ("Pointing_Up", .9, "Right", .7)]))
    camara = CamaraFalsa()
    i = InterpreteDeGestos(exigir_candado=True, puntero_continuo=True)
    b = BucleDeGestos(camara, lambda _: None, fps=60, interprete=i, crear_detector=lambda: detector)
    b._a_imagen = lambda marco: marco
    try:
        b.arrancar()
        assert i.diagnostico["habilitado"]
        camara.marco = None
        assert esperar_hasta(lambda: not i.diagnostico.get("habilitado"))
    finally:
        b.parar()
