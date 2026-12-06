import json
from pathlib import Path

import pytest

from gestos_engine import InterpreteDeGestos, LLAVE
from gestos_registro import reproducir_toma
from tests.test_gestos import mano


def test_indice_confirmado_admite_recorrido_corto():
    i = InterpreteDeGestos(exigir_candado=True)
    llave = mano(LLAVE, x=.1)
    assert i.observar([llave, mano("Pointing_Up", x=.4)], 0.) == []
    assert i.observar([llave, mano("Pointing_Up", x=.51)], .1) == []
    assert i.diagnostico["deslizamiento_umbral"] == .25
    assert i.observar([llave, mano("Pointing_Up", x=.61)], .2) == ["gesto_pestana_siguiente"]
    assert i.diagnostico["deslizamiento_umbral"] == .20


@pytest.mark.parametrize("gesto,confianza", [("None", .9), (LLAVE, .9), ("Pointing_Up", .59)])
def test_recorrido_corto_no_se_aplica_a_otras_poses_o_confianza_baja(gesto, confianza):
    i = InterpreteDeGestos(exigir_candado=True)
    llave = mano(LLAVE, x=.1)
    # Primero asignar papeles; dos palmas sin asignación son ambiguas.
    i.observar([llave, mano(x=.4)], 0.)
    for n, x in enumerate((.4, .51, .61), 1):
        assert i.observar([llave, mano(gesto, confianza=confianza, x=x)], .1*n) == []
    assert i.diagnostico["deslizamiento_umbral"] == .25


def test_perder_permiso_exige_confirmar_indice_de_nuevo():
    i = InterpreteDeGestos(exigir_candado=True)
    llave = mano(LLAVE, x=.1)
    for n, x in enumerate((.4, .45, .5)):
        assert i.observar([llave, mano("Pointing_Up", x=x)], .1*n) == []
    assert i.diagnostico["indice_veces"] == 3
    i.observar([llave], .3)
    assert i.diagnostico["indice_veces"] == 0
    assert i.observar([llave, mano("Pointing_Up", x=.61)], .4) == []
    assert i.diagnostico["deslizamiento_umbral"] == .25


def test_golpe_real_68_se_recupera_sin_alterar_reproduccion_historica():
    ruta = Path(__file__).parent / "fixtures/deslizamiento_indice_2026-10-11.json"
    toma = json.loads(ruta.read_text(encoding="utf-8"))
    original = reproducir_toma(toma)
    assert original["eventos"] == []
    assert original["diferencias"] == []
    assert original["configuracion"]["desplazamiento_indice_minimo"] is None
    ajuste = reproducir_toma(toma, {"desplazamiento_indice_minimo": .2})
    assert [e["intencion"] for e in ajuste["eventos"]] == ["gesto_pestana_anterior"]


@pytest.mark.parametrize("valor", [-.1, 0, 2, float("nan"), True])
def test_umbral_indice_invalido_no_arranca(valor):
    with pytest.raises(ValueError, match="desplazamiento con índice"):
        InterpreteDeGestos(desplazamiento_indice_minimo=valor)


def test_pose_confirmada_tolera_el_parpadeo_durante_el_golpe():
    i = InterpreteDeGestos(exigir_candado=True)
    llave = mano(LLAVE, x=.1)
    for n, x in enumerate((.4, .4, .4)):
        assert i.observar([llave, mano("Pointing_Up", x=x)], .1*n) == []
    assert i.observar([llave, mano(LLAVE, confianza=.55, x=.61)], .3) == ["gesto_pestana_siguiente"]


def test_tolerancia_no_retiene_permiso_de_la_llave():
    i = InterpreteDeGestos(exigir_candado=True)
    llave = mano(LLAVE, x=.1)
    for n in range(3):
        i.observar([llave, mano("Pointing_Up", x=.4)], .1*n)
    assert i.observar([mano(LLAVE, confianza=.55, x=.1), mano(x=.61)], .3) == []
    assert i.diagnostico["indice_hasta"] == 0.
    assert not i.diagnostico["habilitado"]


def test_pose_confirmada_caduca_y_victoria_la_cancela():
    i = InterpreteDeGestos(exigir_candado=True)
    llave = mano(LLAVE, x=.1)
    for n in range(3):
        i.observar([llave, mano("Pointing_Up", x=.4)], .1*n)
    assert i.observar([llave, mano(LLAVE, x=.4)], 1.) == []
    assert i.observar([llave, mano(LLAVE, x=.51)], 1.1) == []
    assert i.observar([llave, mano(LLAVE, x=.61)], 1.2) == []
    assert i.diagnostico["deslizamiento_umbral"] == .25
    i.reiniciar()
    for n in range(3):
        i.observar([llave, mano("Pointing_Up", x=.4)], .1*n)
    assert i.observar([llave, mano("Victory", x=.61)], .3) == []
    assert i.diagnostico["indice_hasta"] == 0.


def test_golpe_derecho_real_recuperado_por_tolerancia_de_pose():
    ruta = Path(__file__).parent / "fixtures/deslizamiento_pose_2026-10-11.json"
    toma = json.loads(ruta.read_text(encoding="utf-8"))
    original = reproducir_toma(toma)
    assert original["eventos"] == []
    assert original["diferencias"] == []
    nuevo = reproducir_toma(toma, {"tolerancia_indice": .6})
    assert [e["intencion"] for e in nuevo["eventos"]] == ["gesto_pestana_siguiente"]
