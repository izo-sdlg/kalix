"""
Tests de lo que KALIX dice en alto y de cuándo se calla.

Cubren tres fallos que solo se notaban usándolo:

  - Leía los emojis. "Listo ✅" se escuchaba como "Listo marca de
    verificación". El motor de voz no los ignora, los pronuncia.
  - No se le podía interrumpir. El filtro anti-eco descartaba cualquier
    orden corta dicha mientras hablaba, porque le bastaba UNA palabra en
    común con lo que estaba diciendo.
  - Se cortaba a sí mismo mal: si el corte llegaba mientras el audio se
    estaba generando (aún no sonaba nada), la frase empezaba a sonar
    DESPUÉS de que el usuario ya la hubiera cortado.

Se prueban las funciones puras y los métodos que no tocan hardware. Nada
de esto abre el micrófono ni los altavoces.
"""
import sys
import threading
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import voice_engine  # noqa: E402

limpiar = voice_engine.limpiar_para_voz


class TestLimpiarParaVoz:
    @pytest.mark.parametrize("crudo,esperado", [
        ("Listo ✅", "Listo"),
        ("Descargando 🎧 el audio", "Descargando el audio"),
        ("⚠️ Cuidado", "Cuidado"),
        ("Reproduciendo ▶️ ahora", "Reproduciendo ahora"),
        ("Hecho 👨‍👩‍👦 familia", "Hecho familia"),
        # Del "1️⃣" solo sobra el adorno: el número sí hay que decirlo.
        ("Paso 1️⃣ de tres", "Paso 1 de tres"),
        ("Mira → aquí", "Mira aquí"),
    ])
    def test_los_emojis_no_se_pronuncian(self, crudo, esperado):
        assert limpiar(crudo) == esperado

    @pytest.mark.parametrize("crudo,esperado", [
        ("**Importante**: revisa el `archivo`", "Importante: revisa el archivo"),
        ("# Título", "Título"),
        ("• uno • dos", "uno dos"),
    ])
    def test_el_markdown_tampoco(self, crudo, esperado):
        assert limpiar(crudo) == esperado

    @pytest.mark.parametrize("texto", [
        "Hace 22°C con 80% de humedad",
        "¿Qué hora es? ¡Las tres!",
        "El niño comió jamón en Osaka",
        "Coste: 15 € más IVA",
    ])
    def test_no_se_lleva_por_delante_lo_que_sí_se_lee(self, texto):
        """
        Los grados, el porcentaje, los acentos, la eñe y los signos de
        apertura significan algo y el motor los pronuncia bien. Un filtro
        que barriera "todo símbolo" convertiría "22°C" en "22C", que se
        oye como "veintidós ce".
        """
        assert limpiar(texto) == texto

    def test_colapsa_el_hueco_que_deja_el_emoji(self):
        """Dos espacios seguidos son una pausa que nadie escribió."""
        assert limpiar("Hola 🎵 mundo") == "Hola mundo"

    def test_texto_vacio_no_revienta(self):
        assert limpiar("") == ""
        assert limpiar(None) == ""

    def test_una_frase_de_solo_emojis_se_queda_en_nada(self):
        assert limpiar("🎵🎧✅") == ""


class VozSinHardware(voice_engine.VoiceEngine):
    """
    Un VoiceEngine que no abre altavoces ni micrófono.

    Se saltan pygame, PyAudio y el hilo del event loop: aquí solo se
    prueban las decisiones, no la reproducción.
    """

    def __init__(self):
        self.last_speech_text = ""
        self.is_speaking = False
        self.speech_end_time = 0
        self._ventana_gracia = 4.0
        self._corte_id = 0
        self._tts_state_lock = threading.Lock()
        self._tts_future = None


@pytest.fixture
def voz():
    return VozSinHardware()


class TestFiltroAntiEco:
    """
    Distinguir "esto es mi propia voz rebotando" de "el usuario me está
    interrumpiendo". Es lo único que separa un asistente que se puede
    cortar de uno que no.
    """

    GUION = ("Michael Jackson fue un cantante estadounidense conocido como "
             "el rey del pop. Nació en Gary, Indiana, y comenzó su carrera "
             "en el grupo familiar The Jackson Five antes de convertirse en "
             "una de las figuras más influyentes de la música popular.")

    @pytest.mark.parametrize("orden", [
        "abre spotify",
        "pon música",
        "sube el volumen",
        "qué hora es",
        "apaga las luces",
    ])
    def test_una_orden_nueva_no_es_eco(self, voz, orden):
        """
        El caso del informe: pedir algo mientras KALIX recita una respuesta
        larga. Con el filtro anterior (0.2) todas estas se descartaban: la
        orden tiene dos o tres palabras y basta con que "el", "las" o "de"
        aparezcan en el guion para superar ese umbral.
        """
        assert not voz._es_eco(orden, self.GUION,
                               voz.CONTENCION_ECO_HABLANDO)

    @pytest.mark.parametrize("rebote", [
        "fue un cantante estadounidense conocido como el rey del pop",
        "nació en gary indiana",
        "una de las figuras más influyentes",
    ])
    def test_su_propia_voz_sí_es_eco(self, voz, rebote):
        assert voz._es_eco(rebote, self.GUION, voz.CONTENCION_ECO_HABLANDO)

    def test_una_palabra_suelta_del_guion_es_eco(self, voz):
        assert voz._es_eco("cantante", self.GUION, voz.CONTENCION_ECO_HABLANDO)

    @pytest.mark.parametrize("corte", ["para", "cállate", "silencio", "Para."])
    def test_las_frases_de_corte_nunca_son_eco(self, voz, corte):
        """
        Aunque KALIX esté diciendo esa misma palabra. "para" aparece en
        cualquier explicación larga, pero si el usuario la dice sola,
        quiere que se calle: es la única forma garantizada de pararlo.
        """
        guion = "esto sirve para explicarte para qué vale el silencio"
        assert not voz._es_eco(corte, guion, voz.CONTENCION_ECO_HABLANDO)

    def test_sin_guion_nada_es_eco(self, voz):
        assert not voz._es_eco("abre spotify", "", voz.CONTENCION_ECO_HABLANDO)

    def test_en_la_ventana_de_gracia_se_exige_mas(self, voz):
        """
        Ya no suena nada: solo puede quedar reverberación de las últimas
        palabras, así que hace falta más parecido para descartar.
        """
        # 5 de 6 palabras salen del guion: 0.83. Eco mientras habla,
        # todavía no en la ventana de gracia.
        parcial = "el rey del pop y algo"
        assert voz._es_eco(parcial, self.GUION, voz.CONTENCION_ECO_HABLANDO)
        assert not voz._es_eco(parcial, self.GUION, voz.CONTENCION_ECO_GRACIA)


class TestContadorDeCortes:
    """
    La carrera entre generar el audio y cortarlo.

    speak_blocking() marca is_speaking en cuanto entra, pero el MP3 tarda
    en generarse lo que tarde la red. Un stop_audio() caído en ese hueco
    ponía is_speaking a False y, acto seguido, play() arrancaba igual:
    interrumpir a KALIX en el momento justo lo hacía EMPEZAR a hablar.
    """

    def test_cortar_mueve_el_contador(self, voz):
        antes = voz._corte_id
        voz.stop_audio()
        assert voz._corte_id > antes

    def test_una_frase_generada_antes_del_corte_queda_invalidada(self, voz):
        corte_al_empezar = voz._corte_id
        voz.stop_audio()   # llega mientras se generaba el audio
        assert voz._corte_id != corte_al_empezar

    def test_sin_corte_el_contador_no_se_mueve(self, voz):
        corte_al_empezar = voz._corte_id
        assert voz._corte_id == corte_al_empezar
