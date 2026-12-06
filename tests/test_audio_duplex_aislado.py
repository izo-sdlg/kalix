import numpy as np

from audio_duplex_aislado import AudioDuplexAislado
from audio_duplex_experimental import FuenteDuplex


def test_ipc_reproduccion_corte_y_cierre_sin_dispositivos():
    motor = AudioDuplexAislado(simulado=True)
    try:
        motor.cargar_pcm(np.ones(16000, dtype=np.int16))
        motor.play()
        assert motor.get_busy()
        with FuenteDuplex(motor) as fuente:
            assert fuente.stream.read(160) == bytes(320)
        motor.stop()
        assert not motor.get_busy()
        assert motor.ultimo_pcm()[0] > 0
    finally:
        motor.close()
    assert motor.cerrado
    assert not motor.diagnostico()["proceso_activo"]
    assert motor.error is None
    motor.close()  # Idempotente; no accede a colas ya cerradas.


def test_pcm_crudo_solo_para_captura_unica_alineada():
    motor = AudioDuplexAislado.__new__(AudioDuplexAislado)
    motor._pares_residual = bytearray(b"\x01\x00\x02\x00\x03\x00")
    motor._pares_crudo = bytearray(b"\x04\x00\x05\x00\x06\x00")
    assert motor.crudo_de_captura(b"\x02\x00\x03\x00") == b"\x05\x00\x06\x00"
    assert motor.crudo_de_captura(b"\x00\x02") is None  # Offset impar.
    assert motor.crudo_de_captura(b"\x09\x00") is None
    motor._pares_residual.extend(b"\x02\x00\x03\x00")
    assert motor.crudo_de_captura(b"\x02\x00\x03\x00") is None  # Ambigua.


def test_palabra_clave_recibe_crudo_sin_consumir_dos_veces():
    motor = AudioDuplexAislado.__new__(AudioDuplexAislado)
    motor._pendiente = bytearray(b"\x01\x00\x02\x00")
    motor._pendiente_crudo = bytearray(b"\x04\x00\x05\x00")
    assert motor.read_para_palabra_clave(1) == b"\x04\x00"
    assert motor.read(1) == b"\x02\x00"
    assert motor._ultimo_pcm_entregado_crudo == b"\x05\x00"
