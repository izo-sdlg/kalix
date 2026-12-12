from types import SimpleNamespace

from kalix_audio_nivel import LectorNivelMic
import kalix_audio_nivel


def test_orbe_usa_pcm_compartido_sin_abrir_otro_dispositivo(monkeypatch):
    fuente = SimpleNamespace(tasa=16000, cerrado=False, error=None)
    contador = [0]
    def foto():
        contador[0] += 1
        return contador[0], b"\x01\x00" * 160
    fuente.ultimo_pcm = foto
    lector = LectorNivelMic(fuente_compartida=fuente)
    bloques = []
    lector._procesar = bloques.append
    lector._vivo = True
    def avanzar(_):
        if contador[0] >= 8:
            lector._vivo = False
    monkeypatch.setattr(kalix_audio_nivel.time, "sleep", avanzar)
    def prohibido():
        raise AssertionError("No abrir otro PyAudio")
    monkeypatch.setattr(kalix_audio_nivel.pyaudio, "PyAudio", prohibido)
    lector._bucle()
    assert len(bloques) == 1
    assert len(bloques[0]) == lector.TROZO * 2
    assert not fuente.cerrado  # El consumidor visual no posee la captura.
    assert not lector.disponible
    assert lector.leer() is None


def test_fallo_de_fuente_apaga_solo_el_lector_visual():
    fuente = SimpleNamespace(tasa=16000, cerrado=False, error="desconectado")
    lector = LectorNivelMic(fuente_compartida=fuente)
    lector._vivo = True
    lector._bucle()
    assert not lector.disponible
    assert "desconectado" in lector.motivo
    assert not fuente.cerrado


def test_lector_pausado_no_hace_rpcs_en_bucle_compartido(monkeypatch):
    llamadas_pcm = []
    pausas = []

    def foto():
        llamadas_pcm.append(1)
        return 1, b"\x01\x00" * 160

    fuente = SimpleNamespace(tasa=16000, cerrado=False, error=None, ultimo_pcm=foto)
    lector = LectorNivelMic(fuente_compartida=fuente)
    lector.pausar(True)
    lector._vivo = True

    def dormir(segundos):
        pausas.append(segundos)
        if len(pausas) >= 3:
            lector._vivo = False

    monkeypatch.setattr(kalix_audio_nivel.time, "sleep", dormir)
    lector._bucle()
    assert llamadas_pcm == []
    assert all(p >= 0.05 for p in pausas)
