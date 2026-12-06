from types import SimpleNamespace

import numpy as np
import pytest

from audio_duplex_aislado import AudioDuplexAislado
from tests.test_palabra_clave import ModeloFalso
from tests.test_palabra_interrupcion_neural import preparar
from wake_word import DetectorPalabraClavePareado


def detector_pareado(crudo, residual):
    detector = DetectorPalabraClavePareado(umbral=.1)
    detector.crudo._detector = ModeloFalso(crudo)
    detector.residual._detector = ModeloFalso(residual)
    return detector


@pytest.mark.parametrize("crudo,residual", [(.2, .01), (.01, .2)])
def test_ambos_contextos_avanzan_aunque_un_canal_detecte(crudo, residual):
    detector = detector_pareado([crudo], [residual])
    assert detector.escuchar_pareado(bytes(2560), np.ones(1280, dtype=np.int16).tobytes())
    assert np.all(detector.crudo._detector.fotogramas[0] == 0)
    assert np.all(detector.residual._detector.fotogramas[0] == 1)
    assert detector.ultima_puntuacion == .2
    detector.reiniciar()
    assert detector.crudo._detector.reinicios == detector.residual._detector.reinicios == 1
    assert detector.ultima_puntuacion == 0


def test_no_se_puede_comparar_canales_de_distinta_longitud():
    detector = detector_pareado([.2], [.2])
    with pytest.raises(ValueError, match="alineados"):
        detector.escuchar_pareado(bytes(2560), bytes(1280))
    assert not detector.crudo._detector.fotogramas


def test_lector_pareado_consume_una_vez_y_conserva_el_restante():
    motor = AudioDuplexAislado.__new__(AudioDuplexAislado)
    motor._pendiente = bytearray(b"\x01\x00\x02\x00")
    motor._pendiente_crudo = bytearray(b"\x04\x00\x05\x00")
    assert motor.read_pareado_para_palabra(1) == (b"\x04\x00", b"\x01\x00")
    assert motor.read(1) == b"\x02\x00"
    assert motor._ultimo_pcm_entregado_crudo == b"\x05\x00"


def test_palabra_residual_cancela_turno_por_la_ruta_real_sin_segundo_lector():
    neural, voz = preparar("")
    detector = detector_pareado([.01], [.2])
    voz._detector_palabra = detector
    lecturas = []
    def leer(cantidad):
        lecturas.append(cantidad)
        return bytes(cantidad*2), np.ones(cantidad, dtype=np.int16).tobytes()
    def prohibido(cantidad):
        raise AssertionError("Segundo consumo del stream")
    voz.microphone.stream = SimpleNamespace(read=prohibido,
        read_para_palabra_clave=prohibido, read_pareado_para_palabra=leer)
    with neural._pensando_con_ia() as turno:
        assert voz.listen(continuous=True) == ""
        assert not neural._turno_vigente(turno)
        assert not voz.is_speaking
    assert lecturas == [1280]


def test_desalineacion_no_abre_la_puerta_del_reconocedor():
    neural, voz = preparar("")
    voz._detector_palabra = detector_pareado([.2], [.2])
    voz.microphone.stream = SimpleNamespace(read=lambda cantidad: bytes(cantidad*2),
        read_pareado_para_palabra=lambda cantidad: (bytes(cantidad*2), bytes(2)))
    with pytest.raises(ValueError, match="alineados"):
        voz.listen(continuous=True)
    assert voz.is_speaking
