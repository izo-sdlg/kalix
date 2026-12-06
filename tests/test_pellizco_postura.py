import json
from pathlib import Path

import pytest

from gestos_engine import InterpreteDeGestos, Mano, LLAVE, dedos_extendidos
from gestos_registro import RegistroDeGestos, reproducir_toma
from tests.test_gestos import mano, alimentar


CASOS = json.loads((Path(__file__).parent / "fixtures/pellizco_raton_2026-10-03.json")
                   .read_text(encoding="utf-8"))


@pytest.mark.parametrize("caso", CASOS, ids=lambda c: f"{c['origen']}:{c['t']:.3f}")
def test_pellizcos_y_falsos_de_raton_medidos(caso):
    m = Mano(**caso["mano"])
    assert dedos_extendidos(m.puntos, m.tamano) == caso["postura_valida"]
    llave = mano(LLAVE, x=.2)
    abierto = mano(x=m.muneca[0])
    i = InterpreteDeGestos(exigir_candado=True)
    salida = alimentar(i, [[llave, abierto]] * 3 + [[llave, m], [llave, m]])
    assert salida.count("gesto_clic") == int(caso["postura_valida"])


def test_recuperar_postura_con_puntas_juntas_exige_abrir_de_nuevo():
    dato = next(c for c in CASOS if not c["postura_valida"])
    doblada = Mano(**dato["mano"])
    x = doblada.muneca[0]
    llave, abierta, cerrada = mano(LLAVE, x=.2), mano(x=x), mano(separacion=.13, x=x)
    i = InterpreteDeGestos(exigir_candado=True)
    assert alimentar(i, [[llave, abierta]] * 3 + [[llave, cerrada]]) == ["gesto_clic"]
    assert alimentar(i, [[llave, doblada], [llave, cerrada]] * 3) == []
    assert alimentar(i, [[llave, abierta]] * 3 + [[llave, cerrada]]) == ["gesto_clic"]


def test_postura_no_depende_de_distancia_ni_rotacion_de_la_mano():
    for caso in CASOS:
        m = caso["mano"]
        w, h = m["tamano"]
        # Rotación de 90 grados y escalado en píxeles de una imagen rectangular.
        transformados = [(1 - 2*y*h/w, 2*x*w/h) for x, y in m["puntos"]]
        assert dedos_extendidos(transformados, m["tamano"]) == caso["postura_valida"]


def test_toma_antigua_conserva_la_regla_sin_postura_salvo_comparacion():
    doblada = Mano(**next(c for c in CASOS if not c["postura_valida"])["mano"])
    llave, abierta = mano(LLAVE, x=.2), mano(x=doblada.muneca[0])
    i = InterpreteDeGestos(exigir_candado=True, exigir_pose_pellizco=False,
                          confirmacion_apertura=1)
    r = RegistroDeGestos(i)
    for t, manos in enumerate([[llave, abierta], [llave, doblada]]):
        salida = i.observar(manos, t)
        r.anotar(manos, t, salida, i.diagnostico)
    r.datos["configuracion"].pop("exigir_pose_pellizco")
    r.datos["configuracion"].pop("angulo_dedos_minimo")
    r.datos["configuracion"].pop("confirmacion_apertura")
    assert len(reproducir_toma(r.datos)["eventos"]) == 1
    assert reproducir_toma(r.datos)["diferencias"] == []
    assert reproducir_toma(r.datos, {"exigir_pose_pellizco": True})["eventos"] == []


def test_geometria_incompleta_o_degenerada_no_prepara_clic():
    assert not dedos_extendidos([])
    assert not dedos_extendidos([(0., 0.)] * 21)
    assert not dedos_extendidos(mano().puntos, (0, 480))


def test_apertura_de_un_fotograma_del_silencio_no_arma_un_clic():
    datos = json.loads((Path(__file__).parent / "fixtures/apertura_espuria_2026-10-03.json")
                       .read_text(encoding="utf-8"))
    original = reproducir_toma(datos)
    assert original["diferencias"] == []
    assert [e["intencion"] for e in original["eventos"]] == ["gesto_clic"]
    corregido = reproducir_toma(datos, {"confirmacion_apertura": 3})
    assert corregido["eventos"] == []


def test_apertura_espuria_no_repite_un_pellizco_sostenido():
    llave, abierta, cerrada = mano(LLAVE, x=.2), mano(x=.7), mano(separacion=.13, x=.7)
    i = InterpreteDeGestos(exigir_candado=True)
    assert alimentar(i, [[llave, abierta]] * 3 + [[llave, cerrada]]) == ["gesto_clic"]
    assert alimentar(i, [[llave, abierta], [llave, cerrada]] * 5) == []
    assert alimentar(i, [[llave, abierta]] * 3 + [[llave, cerrada]]) == ["gesto_clic"]


def test_no_confirma_apertura_a_traves_de_una_ausencia_de_permiso():
    llave, abierta, cerrada = mano(LLAVE, x=.2), mano(x=.7), mano(separacion=.13, x=.7)
    i = InterpreteDeGestos(exigir_candado=True)
    assert alimentar(i, [[llave, abierta]] * 2 + [[llave], [llave, abierta],
                                               [llave, cerrada]]) == []
    assert not i.diagnostico["pellizco_preparado"]
    assert alimentar(i, [[llave, abierta]] * 3 + [[llave, cerrada]]) == ["gesto_clic"]
