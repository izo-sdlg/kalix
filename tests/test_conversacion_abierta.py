"""Contrato elegido por el usuario: cualquier petición interrumpe sin nombre."""
import time
from types import SimpleNamespace

import pytest

from tests import arnes
from tests.test_fusible_eco import VozSinHardware, AudioFalso, _ReconocedorFalso, _MicroFalso


def preparar(texto):
    voz = VozSinHardware()
    # Incluso una preferencia antigua activa debe quedar retirada al aplicar.
    voz._aplicar_palabra_clave(SimpleNamespace(get=lambda *a: True))
    voz.umbral_manual = 500
    voz.recognizer = _ReconocedorFalso()
    voz.recognizer.audio = AudioFalso(segundos=2)
    voz.microphone = _MicroFalso()
    voz._transcribir = lambda audio: texto
    voz.is_speaking = True
    voz.last_speech_text = "La fotosíntesis transforma luz en energía química"
    voz.speech_start_time = time.time() - 5
    neural = arnes.nuevo_despachador()
    neural.voice = voz
    return neural, voz


@pytest.mark.parametrize("peticion", ["qué hora es", "abre el navegador",
                                     "cuéntame una historia de piratas"])
def test_peticion_normal_corta_y_sustituye_turno_sin_palabra(peticion):
    neural, voz = preparar(peticion)
    with neural._pensando_con_ia() as turno:
        texto = voz.listen(continuous=True)
        assert texto == peticion and texto.interrumpio
        assert not voz.is_speaking
        assert neural.encolar(texto, origen="voz") is not None
        assert not neural._turno_vigente(turno)
    assert neural._cola.qsize() == 1


def test_eco_no_corta_ni_sustituye_turno():
    neural, voz = preparar("La fotosíntesis transforma luz en energía química")
    with neural._pensando_con_ia() as turno:
        assert voz.listen(continuous=True) == ""
        assert neural._turno_vigente(turno)
    assert voz.is_speaking and neural._cola.empty()


def test_para_sigue_cortando_con_el_fusible_activado():
    _, voz = preparar("para")
    voz.fusible_saltado = True
    assert voz.listen(continuous=True) == "para" and not voz.is_speaking


def test_ajuste_antiguo_no_reinstala_ningun_detector():
    _, voz = preparar("")
    voz._detector_palabra = object()
    voz._palabra_por_texto = True
    voz._palabra_hasta = time.time() + 8
    voz._aplicar_palabra_clave(SimpleNamespace(get=lambda *a: True))
    assert not voz.palabra_clave_activa and voz._detector_palabra is None
    assert not voz._palabra_por_texto and voz._palabra_hasta == 0
