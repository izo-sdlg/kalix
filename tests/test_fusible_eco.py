"""
Tests del blindaje anti-bucle (PLAN_ANTIECO, Fase 1.2).

Qué se blinda, y por qué después de haberlo arreglado
-----------------------------------------------------
El bucle está resuelto: cuatro mediciones tras la Fase 1 dan 0,0 falsos
comandos por minuto, incluso con el sintetizador a volumen máximo. Pero
esa defensa es **de nivel**: funciona porque el eco de los altavoces llega
al micrófono por debajo del umbral de escucha. Cambia la sala, el
micrófono o el volumen de Windows y vuelve a estar por encima — y no hay
nada en el código que se entere.

Esto es lo que se entera. Tres piezas:

1. **El sello de la captura (A1).** La ventana de gracia se comparaba
   contra `time.time()` DESPUÉS de transcribir, y Whisper tarda de 1 a 4
   segundos: un audio grabado en pleno eco llegaba con la gracia caducada
   y no se comprobaba nada.

2. **El registro de lo dicho (A2 y A3).** Se compara contra todo lo que
   sonó mientras se grababa, por solapamiento de intervalos, en vez de
   contra `last_speech_text` -que se sobrescribe- leído en un instante
   -que puede ser el equivocado-.

3. **El fusible.** Si aun así se cuelan cinco seguidas, KALIX lo dice y
   se protege. Lo que NO hace es quedarse sordo: mientras habla sigue
   atendiendo las frases de corte, porque poder mandarle callar es la
   propiedad que no se puede perder.
"""
import sys
import threading
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import voice_engine  # noqa: E402
from voice_engine import VoiceEngine  # noqa: E402


class VozSinHardware(VoiceEngine):
    """Un VoiceEngine sin altavoces ni micrófono, con el estado del filtro."""

    def __init__(self):
        import collections
        self.last_speech_text = ""
        self.is_speaking = False
        self.speech_start_time = 0.0
        self.speech_end_time = 0.0
        self._ventana_gracia = 4.0
        self._corte_id = 0
        self._tts_state_lock = threading.Lock()
        self._tts_future = None
        self._escucha_cancelada = threading.Event()
        self._dicho = collections.deque(maxlen=self.FRASES_RECORDADAS)
        self._sospechas = 0
        self._ultima_sospecha = 0.0
        self.fusible_saltado = False
        self.avisos = []
        self.aviso_de_bucle = self.avisos.append


@pytest.fixture
def voz():
    return VozSinHardware()


class AudioFalso:
    """Lo que devuelve recognizer.listen(): PCM y sus parámetros."""

    def __init__(self, segundos=2.0, tasa=16000, ancho=2):
        self.frame_data = b"\0" * int(segundos * tasa * ancho)
        self.sample_rate = tasa
        self.sample_width = ancho


class TestLaDuracionDeLaCaptura:
    """El sello de tiempo (A1) necesita saber cuánto duró el audio."""

    def test_calcula_los_segundos(self):
        assert voice_engine._duracion_de(AudioFalso(3.0)) == pytest.approx(3.0)

    def test_un_objeto_raro_no_revienta(self):
        """
        Devolver 0 es lo conservador: la captura se trata como si hubiera
        ocurrido entera al final, que es cuando más probable es que
        solape con la voz de KALIX.
        """
        assert voice_engine._duracion_de(object()) == 0.0


class TestLoQueSonaba:
    """
    Contra qué se compara una captura. El arreglo de A2 y A3.
    """

    def test_una_captura_que_solapa_encuentra_su_guion(self, voz):
        voz._apuntar_lo_dicho("hablo del sistema solar", 100.0, 110.0, 3.0)
        sonando, gracia = voz._lo_que_sonaba(105.0, 108.0)
        assert sonando == ["hablo del sistema solar"]
        assert gracia == []

    def test_una_captura_que_abarca_dos_frases_las_ve_las_dos(self, voz):
        """
        El agujero A2: `last_speech_text` solo guardaba la última, así que
        una captura larga se comparaba contra media verdad y la contención
        se hundía.
        """
        voz._apuntar_lo_dicho("primera frase", 100.0, 104.0, 2.5)
        voz._apuntar_lo_dicho("segunda frase", 104.5, 109.0, 2.5)
        sonando, _ = voz._lo_que_sonaba(103.0, 106.0)
        assert sonando == ["primera frase", "segunda frase"]

    def test_lo_recien_terminado_cuenta_como_gracia(self, voz):
        voz._apuntar_lo_dicho("acabo de callarme", 100.0, 110.0, 4.0)
        sonando, gracia = voz._lo_que_sonaba(111.0, 113.0)
        assert sonando == []
        assert gracia == ["acabo de callarme"]

    def test_pasada_la_gracia_ya_no_cuenta(self, voz):
        voz._apuntar_lo_dicho("hace rato de esto", 100.0, 110.0, 4.0)
        assert voz._lo_que_sonaba(120.0, 122.0) == ([], [])

    def test_lo_anterior_a_la_captura_no_cuenta(self, voz):
        voz._apuntar_lo_dicho("dicho antes", 100.0, 105.0, 2.0)
        assert voz._lo_que_sonaba(120.0, 125.0) == ([], [])

    def test_la_frase_que_suena_ahora_tambien_cuenta(self, voz):
        """
        Todavía no está en el registro -se apunta al terminar-, pero es
        justo la que está haciendo eco.
        """
        voz.is_speaking = True
        voz.last_speech_text = "esto lo estoy diciendo ahora"
        voz.speech_start_time = 100.0
        sonando, _ = voz._lo_que_sonaba(101.0, 103.0)
        assert sonando == ["esto lo estoy diciendo ahora"]

    def test_una_captura_anterior_a_que_empezara_a_hablar_no_la_ve(self, voz):
        voz.is_speaking = True
        voz.last_speech_text = "empecé después"
        voz.speech_start_time = 100.0
        assert voz._lo_que_sonaba(90.0, 95.0) == ([], [])


class TestElFusible:
    """
    La garantía de que un bucle no se desboca.

    No arregla el eco: hace que, si vuelve, KALIX se dé cuenta, lo diga y
    se proteja sin quedarse sordo.
    """

    def paso(self, voz, texto="dime algo raro", sonando=True):
        return voz._fusible_deja_pasar(texto, sonando)

    def test_las_primeras_pasan(self, voz):
        for _ in range(voz.CAPTURAS_PARA_EL_FUSIBLE - 1):
            assert self.paso(voz) is True
        assert not voz.fusible_saltado

    def test_a_la_quinta_salta(self, voz):
        for _ in range(voz.CAPTURAS_PARA_EL_FUSIBLE - 1):
            self.paso(voz)
        assert self.paso(voz) is False
        assert voz.fusible_saltado

    def test_y_lo_dice(self, voz):
        for _ in range(voz.CAPTURAS_PARA_EL_FUSIBLE):
            self.paso(voz)
        assert len(voz.avisos) == 1
        aviso = voz.avisos[0]
        assert "oyendo a mí mismo" in aviso
        assert "cállate" in aviso, "hay que decir cómo callarlo"
        assert "Umbral de escucha" in aviso, "y cómo arreglar la causa"

    def test_una_captura_en_silencio_rompe_la_cadena(self, voz):
        """
        Lo que distingue un bucle de una conversación: en un bucle NUNCA
        hay una captura nacida en silencio, porque no hay nadie hablando.
        """
        for _ in range(voz.CAPTURAS_PARA_EL_FUSIBLE - 1):
            self.paso(voz)
        voz._olvidar_sospechas()          # lo que hace listen() con una limpia
        for _ in range(voz.CAPTURAS_PARA_EL_FUSIBLE - 1):
            assert self.paso(voz) is True
        assert not voz.fusible_saltado

    def test_lo_oido_en_la_ventana_de_gracia_ni_suma_ni_reinicia(self, voz):
        """
        La gracia es tierra de nadie: KALIX ya se calló, así que no es
        seguro que sea eco -no cuenta como sospecha- pero tampoco es una
        captura limpia -no rompe la cadena-.
        """
        for _ in range(voz.CAPTURAS_PARA_EL_FUSIBLE - 1):
            self.paso(voz)
        assert self.paso(voz, sonando=False) is True
        assert voz._sospechas == voz.CAPTURAS_PARA_EL_FUSIBLE - 1
        assert self.paso(voz) is False, "la de gracia reinició la cuenta"

    def test_las_sospechas_caducan(self, voz):
        for _ in range(voz.CAPTURAS_PARA_EL_FUSIBLE - 1):
            self.paso(voz)
        # Como si hubieran pasado cinco minutos: interrumpir de vez en
        # cuando es normal, lo anormal es en ráfaga.
        voz._ultima_sospecha = time.time() - (
            voz.SEGUNDOS_QUE_OLVIDAN_LA_SOSPECHA + 1)
        assert self.paso(voz) is True
        assert not voz.fusible_saltado

    @pytest.mark.parametrize("corte", ["para", "cállate", "cancela",
                                       "silencio", "Cállate."])
    def test_las_frases_de_corte_pasan_siempre(self, voz, corte):
        """
        La propiedad que no se puede perder. Con el fusible saltado y
        KALIX hablando, mandarle callar tiene que seguir funcionando.
        """
        voz.fusible_saltado = True
        assert voz._fusible_deja_pasar(corte, sonando=True) is True

    def test_con_el_fusible_saltado_lo_demas_no_pasa_mientras_habla(self, voz):
        voz.fusible_saltado = True
        assert voz._fusible_deja_pasar("abre spotify", sonando=True) is False

    def test_pero_callado_escucha_igual_que_siempre(self, voz):
        """
        El fusible solo actúa MIENTRAS habla. Con KALIX en silencio no hay
        eco que filtrar y se le habla normal: si no, sería un asistente
        roto en vez de uno protegido.
        """
        voz.fusible_saltado = True
        assert voz._fusible_deja_pasar("abre spotify", sonando=False) is True

    def test_se_puede_rearmar(self, voz):
        for _ in range(voz.CAPTURAS_PARA_EL_FUSIBLE):
            self.paso(voz)
        voz.rearmar_fusible()
        assert not voz.fusible_saltado
        assert voz._fusible_deja_pasar("abre spotify", sonando=True) is True

    def test_sin_nadie_escuchando_el_aviso_no_revienta(self, voz, capsys):
        voz.aviso_de_bucle = None
        for _ in range(voz.CAPTURAS_PARA_EL_FUSIBLE):
            self.paso(voz)
        assert "oyendo a mí mismo" in capsys.readouterr().out


class TestElCaminoCompleto:
    """
    `listen()` de principio a fin con el micrófono y Whisper fingidos.

    Probar las piezas no prueba que el camino funcione: es la lección que
    dejó `comparar_stt.py` cuando todas sus piezas pasaban y `main()`
    reventaba en la primera línea.
    """

    @pytest.fixture
    def voz(self):
        voz = VozSinHardware()
        voz.palabra_clave_activa = False
        voz.recognizer = _ReconocedorFalso()
        voz.microphone = _MicroFalso()
        voz.umbral_manual = 500
        return voz

    def escucha(self, voz, oido, segundos=2.0):
        voz.recognizer.audio = AudioFalso(segundos)
        voz._transcribir = lambda audio: oido
        return voz.listen(continuous=True)

    def test_una_orden_con_kalix_callado_pasa(self, voz):
        assert self.escucha(voz, "abre spotify") == "abre spotify"

    def test_su_propio_eco_se_descarta(self, voz):
        ahora = time.time()
        voz._apuntar_lo_dicho(
            "el teorema de pitágoras dice que en un triángulo rectángulo",
            ahora - 3, ahora + 1, 3.0)
        voz.is_speaking = True
        assert self.escucha(voz, "el teorema de pitágoras dice") == ""

    def test_interrumpirle_pasa_y_le_manda_callar(self, voz):
        ahora = time.time()
        voz._apuntar_lo_dicho("hablo del sistema solar y de los planetas",
                              ahora - 3, ahora + 1, 3.0)
        voz.is_speaking = True
        cortes = voz._corte_id

        assert self.escucha(voz, "abre spotify") == "abre spotify"
        assert voz._corte_id > cortes, "no le mandó callar"

    def test_la_gracia_se_mide_al_grabar_y_no_al_transcribir(self, voz):
        """
        El agujero A1, en el camino real. La transcripción tarda más que
        la ventana de gracia; con el reloj mirado al final, este eco
        pasaba como orden.
        """
        ahora = time.time()
        voz._apuntar_lo_dicho("hablo de los planetas del sistema solar",
                              ahora - 6, ahora - 2, 2.5)

        def transcribir_lento(audio):
            time.sleep(0.3)          # Whisper, en pequeño
            return "hablo de los planetas"

        voz.recognizer.audio = AudioFalso(2.0)
        voz._transcribir = transcribir_lento
        voz._ventana_gracia = 2.5

        assert voz.listen(continuous=True) == "", (
            "el eco pasó porque la gracia se midió después de transcribir")

    def test_el_fusible_corta_el_bucle_en_el_camino_real(self, voz):
        """Cinco ecos seguidos que el filtro no reconoce: se acabó."""
        pasadas = []
        for numero in range(6):
            ahora = time.time()
            voz._dicho.clear()
            voz._apuntar_lo_dicho("hablo largo y tendido de muchas cosas",
                                  ahora - 3, ahora + 1, 3.0)
            voz.is_speaking = True
            pasadas.append(self.escucha(voz, f"ruido inventado {numero}"))

        assert pasadas[-1] == "", "el fusible no cortó"
        assert voz.fusible_saltado
        assert voz.avisos, "saltó sin decirlo"

    def test_hablarle_en_silencio_desarma_la_cuenta(self, voz):
        """
        En el camino real: cuatro sospechas y una orden dicha con KALIX
        callado. La quinta ya no debería hacer saltar nada.
        """
        for numero in range(voz.CAPTURAS_PARA_EL_FUSIBLE - 1):
            ahora = time.time()
            voz._dicho.clear()
            voz._apuntar_lo_dicho("hablo largo y tendido", ahora - 3,
                                  ahora + 1, 3.0)
            voz.is_speaking = True
            self.escucha(voz, f"ruido inventado {numero}")

        voz._dicho.clear()
        voz.is_speaking = False
        assert self.escucha(voz, "qué hora es") == "qué hora es"
        assert voz._sospechas == 0
        assert not voz.fusible_saltado

    def test_y_aun_asi_se_le_puede_callar(self, voz):
        voz.fusible_saltado = True
        ahora = time.time()
        voz._apuntar_lo_dicho("sigo hablando", ahora - 3, ahora + 1, 3.0)
        voz.is_speaking = True
        assert self.escucha(voz, "cállate") == "cállate"


class _ReconocedorFalso:
    def __init__(self):
        self.energy_threshold = 500.0
        self.dynamic_energy_threshold = False
        self.audio = None

    def listen(self, source, timeout=None, phrase_time_limit=None):
        return self.audio

    def adjust_for_ambient_noise(self, source, duration=1):
        pass


class _MicroFalso:
    stream = None

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def test_subir_umbral_en_aplicar_config_rearma_fusible(monkeypatch):
    import types
    voz = VozSinHardware()
    voz.recognizer = _ReconocedorFalso()
    voz.umbral_manual = 300
    voz.fusible_saltado = True
    voz._sospechas = 5
    voz.salida_audio = object()
    voz.seleccionar_microfono = lambda idx: True
    voz._whisper_config_lock = threading.Lock()
    voz.whisper_modelo, voz.whisper_computo, voz.whisper_hilos = "small", "int8", 0
    voz._whisper_generacion = 0
    voz._aplicar_palabra_clave = lambda cfg: None

    valores = {("Voice", "energy_threshold"): 300, ("Voice", "mic_index"): -1, ("System", "voice_enabled"): True}
    cfg = types.SimpleNamespace(get=lambda sec, clv, default=None: valores.get((sec, clv), default))

    voz.aplicar_config(cfg)
    assert voz.fusible_saltado is True

    valores[("Voice", "energy_threshold")] = 500
    voz.aplicar_config(cfg)
    assert voz.fusible_saltado is False
    assert voz._sospechas == 0
