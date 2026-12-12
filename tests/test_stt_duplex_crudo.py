import time
from types import SimpleNamespace

import pytest

from tests.test_fusible_eco import VozSinHardware, AudioFalso, _ReconocedorFalso, _MicroFalso


def preparar(residual, crudo):
    voz = VozSinHardware()
    voz.palabra_clave_activa = False
    voz.umbral_manual = 500
    voz.stt_duplex_crudo_experimental = True
    voz.recognizer = _ReconocedorFalso()
    audio = AudioFalso()
    voz.recognizer.audio = audio
    voz.microphone = _MicroFalso()
    voz.microphone.stream = SimpleNamespace(crudo_de_captura=lambda datos: datos)
    ahora = time.time()
    voz._apuntar_lo_dicho("la fotosíntesis transforma luz en energía química",
                         ahora - 5, ahora + 5, 3.)
    voz.is_speaking = True
    llamadas = []
    def transcribir(datos):
        llamadas.append(datos)
        if datos is audio:
            datos._kalix_confianza = -1.
            return residual
        assert not voz.is_speaking  # Corte antes de la segunda lectura.
        datos._kalix_confianza = -.5
        return crudo
    voz._transcribir = transcribir
    return voz, llamadas


def test_recupera_texto_crudo_de_la_misma_interrupcion_y_conserva_invalidacion():
    voz, llamadas = preparar("gracias", "qué hora es")
    texto = voz.listen(continuous=True)
    assert texto == "qué hora es"
    assert texto.interrumpio
    assert len(llamadas) == 2


@pytest.mark.parametrize("residual", ["", "la fotosíntesis transforma luz en energía química"])
def test_silencio_o_eco_residual_no_habilita_relectura_cruda(residual):
    voz, llamadas = preparar(residual, "abre spotify")
    assert voz.listen(continuous=True) == ""
    assert len(llamadas) == 1


def test_el_texto_crudo_tambien_se_contrasta_con_el_guion():
    voz, llamadas = preparar("gracias", "la fotosíntesis transforma luz en energía química")
    assert voz.listen(continuous=True) == ""
    assert len(llamadas) == 2


def test_freno_durante_relectura_no_devuelve_orden():
    voz, llamadas = preparar("gracias", "qué hora es")
    original = voz._transcribir
    def transcribir(audio):
        texto = original(audio)
        if len(llamadas) == 2:
            voz.cancelar_escucha()
        return texto
    voz._transcribir = transcribir
    assert voz.listen(continuous=True) == ""


@pytest.mark.parametrize("confianza_crudo", [-2., -1., None])
def test_no_empeora_lectura_residual_con_una_cruda_menos_fiable(confianza_crudo):
    voz, llamadas = preparar("quién fue Marie Curie", "quién fue el maricurí")
    original = voz._transcribir
    def transcribir(audio):
        texto = original(audio)
        if len(llamadas) == 2:
            audio._kalix_confianza = confianza_crudo
        return texto
    voz._transcribir = transcribir
    assert voz.listen(continuous=True) == "quién fue marie curie"


def test_google_no_hace_doble_llamada_http_con_duplex():
    voz, llamadas = preparar("abre spotify", "abre spotify")
    voz.motor_stt = "google"
    assert voz.listen(continuous=True) == "abre spotify"
    assert len(llamadas) == 1


def test_fallo_en_relectura_cruda_no_descarta_comando_residual_valido():
    voz, llamadas = preparar("abre spotify", "")

    def transcribir(datos):
        if len(llamadas) >= 1:
            llamadas.append(datos)
            raise RuntimeError("fallo temporal en crudo")
        llamadas.append(datos)
        datos._kalix_confianza = -1.
        return "abre spotify"

    voz._transcribir = transcribir
    texto = voz.listen(continuous=True)
    assert texto == "abre spotify"
    assert texto.interrumpio
    assert len(llamadas) == 2


def test_microfono_se_cierra_antes_de_transcribir():
    voz, _ = preparar("qué hora es", "qué hora es")
    estados_micro = []

    class MicroEstricto:
        def __init__(self):
            self.abierto = False
            self.stream = SimpleNamespace(crudo_de_captura=lambda datos: datos)

        def __enter__(self):
            assert not self.abierto
            self.abierto = True
            return self

        def __exit__(self, *args):
            self.abierto = False
            return False

    micro = MicroEstricto()
    voz.microphone = micro

    def transcribir(datos):
        estados_micro.append(micro.abierto)
        datos._kalix_confianza = -1.
        return "qué hora es"

    voz._transcribir = transcribir
    assert voz.listen(continuous=True) == "qué hora es"
    assert estados_micro == [False, False]
