from types import SimpleNamespace

from tests import arnes
from tests.test_fusible_eco import VozSinHardware, AudioFalso, _ReconocedorFalso, _MicroFalso


def preparar(texto):
    voz = VozSinHardware()
    voz.palabra_clave_activa = True
    voz._detector_palabra = SimpleNamespace(disponible=True,
        escuchar=lambda pcm: True, reiniciar=lambda: None)
    voz.umbral_manual = 500
    voz.recognizer = _ReconocedorFalso()
    voz.recognizer.audio = AudioFalso()
    voz.microphone = _MicroFalso()
    voz.microphone.SAMPLE_RATE = 16000
    voz.microphone.SAMPLE_WIDTH = 2
    voz.microphone.stream = SimpleNamespace(read=lambda cantidad: bytes(cantidad*2))
    voz._transcribir = lambda audio: texto
    voz.is_speaking = True
    neural = arnes.nuevo_despachador()
    neural.voice = voz
    voz.al_interrumpir_palabra = neural.cancelar_en_curso
    return neural, voz


def test_palabra_invalida_turno_aunque_despues_no_haya_frase():
    neural, voz = preparar("")
    with neural._pensando_con_ia() as turno:
        assert voz.listen(continuous=True) == ""
        assert not neural._turno_vigente(turno)
        assert not voz.is_speaking and not neural.pensando


def test_pregunta_tras_palabra_conserva_evidencia_de_interrupcion():
    neural, voz = preparar("qué hora es")
    texto = voz.listen(continuous=True)
    assert texto.interrumpio and not voz.is_speaking
    assert neural.encolar(texto, origen="voz") is not None
    assert neural._cola.qsize() == 1


def test_fallo_del_callback_no_impide_el_corte_local():
    neural, voz = preparar("qué hora es")
    def fallo():
        raise RuntimeError("callback")
    voz.al_interrumpir_palabra = fallo
    texto = voz.listen(continuous=True)
    assert texto.interrumpio and not voz.is_speaking
