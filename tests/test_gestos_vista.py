"""La vista comparte inferencia, conserva un solo fotograma y no afecta a los comandos."""
from unittest.mock import Mock

import numpy as np
import pytest

from gestos_puntero import PunteroRelativo
from gestos_vista import preparar_vista
from tests.test_gestos import mano
from tests.test_gestos_camara import bucle_de_prueba, esperar_hasta  # noqa: F401


def test_la_vista_es_espejo_sin_modificar_el_fotograma_compartido():
    marco = np.zeros((480, 640, 3), np.uint8)
    marco[0, 0] = (0, 0, 255)
    original = marco.copy()
    vista = preparar_vista(marco, [], {}, [])
    assert vista["rgb"][0, -1].tolist() == [255, 0, 0]
    assert np.array_equal(marco, original)
    manos = [mano("Open_Palm", x=.1), mano("Victory", x=.7)]
    vista = preparar_vista(marco, manos, {"llave": 0, "actor": 1, "habilitado": True}, [])
    assert vista["manos"] == ["Llave: Palma abierta · 90%", "Actora: V de victoria · 90%"]


def test_la_sensibilidad_escala_el_recorrido_sin_perder_movimientos_pequenos():
    distancias = []
    for sensibilidad in (.30, 1.):
        p = PunteroRelativo(sensibilidad)
        p.observar((.3, .5), 0.)
        recorrido = p.observar((.335, .5), .1)[0]
        assert recorrido > 0
        recorrido += p.observar((.5, .5), .2)[0]
        recorrido += sum(p.observar((.7, .5), .2 + n / 15)[0] for n in range(1, 31))
        distancias.append(recorrido)
    assert distancias[0] == pytest.approx(distancias[1] * .30)
    assert 0 < distancias[0] <= .4 * .6


@pytest.mark.parametrize("error_dibujo", [False, True])
def test_camara_oculta_no_renderiza_y_un_fallo_de_vista_no_detiene_gestos(
        bucle_de_prueba, monkeypatch, error_dibujo):
    import gestos_vista
    dibujar = Mock(side_effect=RuntimeError("dibujo no disponible")) if error_dibujo else Mock(wraps=preparar_vista)
    monkeypatch.setattr(gestos_vista, "preparar_vista", dibujar)
    b = bucle_de_prueba()
    try:
        b.arrancar()
        assert esperar_hasta(lambda: b._detector.llamadas >= 3)
        dibujar.assert_not_called()
        assert b.tomar_vista(True) is None
        assert esperar_hasta(lambda: b._vista is not None)
        vista = b.tomar_vista(True)
        assert ("error" in vista) == error_dibujo
        assert b.activo and b.error is None
        b.tomar_vista(False)
        assert b._vista is None and not b._ver_camara.is_set()
    finally:
        b.parar()
    assert b._vista is None
