import numpy as np
import pytest

from audio_duplex_experimental import MotorDuplex, FuenteDuplex


class AecFalso:
    def __init__(self):
        self.pares = []

    def process(self, near, far):
        self.pares.append((near.copy(), far.copy()))
        return near - far


def test_referencia_es_el_pcm_enviado_y_lector_recibe_residual():
    aec = AecFalso()
    motor = MotorDuplex(aec)
    motor.cargar_pcm(np.full(320, 100, dtype=np.int16))
    motor.play()
    with FuenteDuplex(motor) as fuente:
        salida = motor.procesar(np.full(160, 130, dtype=np.int16).tobytes(), 160)
        assert np.array_equal(np.frombuffer(salida, dtype=np.int16), aec.pares[-1][1])
        assert np.all(np.frombuffer(fuente.stream.read(160), dtype=np.int16) == 30)
    assert motor.get_pos() == 10
    assert motor.get_busy()
    motor.procesar(np.zeros(160, dtype=np.int16).tobytes(), 160)
    assert not motor.get_busy()


def test_corte_vacia_salida_y_la_referencia_sigue_en_silencio():
    aec = AecFalso()
    motor = MotorDuplex(aec)
    motor.cargar_pcm(np.ones(1600, dtype=np.int16))
    motor.play()
    motor.procesar(bytes(320), 160)
    motor.stop()
    assert motor.procesar(bytes(320), 160) == bytes(320)
    assert len(aec.pares) == 2  # Mismo AEC, no reset al cortar.
    assert not np.any(aec.pares[-1][1])


def test_una_nueva_escucha_no_entrega_audio_de_la_anterior():
    motor = MotorDuplex(AecFalso())
    with FuenteDuplex(motor):
        motor.procesar(np.ones(160, dtype=np.int16).tobytes(), 160)
    with FuenteDuplex(motor):
        motor.procesar(np.full(160, 2, dtype=np.int16).tobytes(), 160)
        assert np.all(np.frombuffer(motor.read(160), dtype=np.int16) == 2)


def test_cierre_no_bloquea_lector():
    motor = MotorDuplex(AecFalso())
    motor.cerrado = True
    with pytest.raises(RuntimeError, match="cerrado"):
        motor.read(160)


def test_no_se_abre_un_segundo_consumidor_de_comandos():
    motor = MotorDuplex(AecFalso())
    with FuenteDuplex(motor):
        with pytest.raises(RuntimeError, match="Ya hay"):
            FuenteDuplex(motor).__enter__()


def test_voice_engine_corta_y_lee_posicion_de_la_salida_inyectada():
    import threading
    from voice_engine import VoiceEngine
    motor = MotorDuplex(AecFalso())
    motor.cargar_pcm(np.ones(1600, dtype=np.int16))
    motor.play()
    motor.procesar(bytes(320), 160)
    voz = VoiceEngine.__new__(VoiceEngine)
    voz.salida_audio = motor
    voz.is_speaking = True
    voz._tts_state_lock = threading.Lock()
    voz._tts_future = None
    voz._corte_id = 0
    assert voz.posicion_ms() == 10
    voz.stop_audio()
    assert voz._corte_id == 1
    assert not voz.is_speaking
    assert voz.posicion_ms() == -1
    assert not motor.get_busy()


def test_un_fallo_de_salida_no_impide_invalidar_el_turno():
    import threading
    from voice_engine import VoiceEngine
    class SalidaRota:
        def stop(self):
            raise RuntimeError("desconectada")
        def unload(self):
            raise RuntimeError("desconectada")
    voz = VoiceEngine.__new__(VoiceEngine)
    voz.salida_audio = SalidaRota()
    voz._tts_state_lock = threading.Lock()
    voz._tts_future = None
    voz._corte_id = 0
    voz.stop_audio()
    assert voz._corte_id == 1
    assert not voz.is_speaking


def test_solo_se_rearma_un_desbordamiento_anterior_a_cualquier_exposicion(monkeypatch, tmp_path):
    import sys
    from types import SimpleNamespace
    from audio_duplex_experimental import AudioDuplexExperimental
    class Aec(AecFalso):
        def __init__(self, **kwargs):
            super().__init__()
            self.reinicios = 0
        def reset(self):
            self.reinicios += 1
    callbacks = []
    class Stream:
        def get_input_latency(self): return .02
        def get_output_latency(self): return .1
        def start_stream(self): pass
        def stop_stream(self): pass
        def close(self): pass
    class Pa:
        def open(self, **kwargs):
            callbacks.append(kwargs["stream_callback"])
            assert kwargs["frames_per_buffer"] == 320
            return Stream()
        def terminate(self): pass
    monkeypatch.setitem(sys.modules, "pywebrtc_audio", SimpleNamespace(EchoCanceller=Aec))
    monkeypatch.setitem(sys.modules, "pyaudio", SimpleNamespace(PyAudio=Pa, paInt16=8,
                                                              paContinue=0, paAbort=2))
    directorio = tmp_path / "toma_nueva"
    motor = AudioDuplexExperimental(directorio_registro=directorio)
    assert directorio.is_dir()
    with pytest.raises(FileExistsError):
        AudioDuplexExperimental(directorio_registro=directorio)
    tiempos = {"current_time": 1.}
    callback = callbacks[0]
    assert callback(bytes(640), 320, tiempos, 6)[1] == 0
    assert motor.reinicios_arranque == 1
    assert motor.error is None
    # Durante una captura el mismo fallo no se oculta como silencio.
    with FuenteDuplex(motor):
        assert callback(bytes(640), 320, tiempos, 6)[1] == 2
        assert "Desbordamiento" in motor.error
    motor.close()
    assert motor.cerrado
    assert len(motor.archivos_continuos) == 3
    import wave
    for ruta in motor.archivos_continuos:
        with wave.open(str(ruta), "rb") as archivo:
            assert archivo.getnchannels() == 1
            assert archivo.getframerate() == 16000
            assert archivo.getnframes() == 320


def test_queue_full_y_excepcion_sin_texto_marcan_error_no_vacio(monkeypatch):
    import queue
    import sys
    from types import SimpleNamespace
    from audio_duplex_experimental import AudioDuplexExperimental

    callbacks = []

    class Stream:
        def get_input_latency(self): return .02
        def get_output_latency(self): return .1
        def start_stream(self): pass
        def stop_stream(self): pass
        def close(self): pass

    class Pa:
        def open(self, **kwargs):
            callbacks.append(kwargs["stream_callback"])
            return Stream()
        def terminate(self): pass

    monkeypatch.setitem(sys.modules, "pywebrtc_audio", SimpleNamespace(EchoCanceller=lambda **kw: AecFalso()))
    monkeypatch.setitem(sys.modules, "pyaudio", SimpleNamespace(PyAudio=Pa, paInt16=8,
                                                              paContinue=0, paAbort=2))
    motor = AudioDuplexExperimental()
    try:
        motor.abrir_lectura()
        motor._entrada = queue.Queue(maxsize=1)
        motor._entrada.put_nowait(b"ocupado")
        with pytest.raises(RuntimeError, match="Cola de entrada duplex desbordada"):
            motor.procesar(bytes(640), 320)

        motor._entrada = queue.Queue(maxsize=1)
        motor._entrada.put_nowait(b"previo")
        estado = callbacks[0](bytes(640), 320, {"current_time": 1.}, 0)[1]
        assert estado == 2
        assert motor.error
        with pytest.raises(RuntimeError):
            motor.get_busy()

        # Excepción con str(fallo) == "" también deja motor.error no vacío.
        motor2 = AudioDuplexExperimental()
        try:
            def romper(*args):
                raise RuntimeError()
            motor2.procesar = romper
            assert callbacks[1](bytes(640), 320, {"current_time": 1.}, 0)[1] == 2
            assert motor2.error == "RuntimeError"
            with pytest.raises(RuntimeError, match="RuntimeError"):
                motor2.get_busy()
        finally:
            motor2.close()
    finally:
        motor.close()


def test_decodificar_vive_en_core_y_reexporta_en_herramienta():
    from audio_duplex_experimental import decodificar as decodificar_core
    from herramientas.evaluar_aec_grabado import decodificar as decodificar_herramienta
    assert decodificar_core is decodificar_herramienta
