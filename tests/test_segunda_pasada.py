"""
Tests de la segunda pasada del reconocedor (paso 3).

Cuando la primera lectura devuelve algo corto que KALIX no entiende, se
relee EL MISMO audio sesgando hacia el vocabulario de órdenes. Es el único
caso en que compensa: la alternativa era mandarlo al chat con la IA, que
cuesta segundos y una llamada de red, bastante más que una relectura.

Por qué solo así y no siempre: sesgar hacia las órdenes hunde el dictado
libre. Medido sobre 12 frases largas, con el sesgo aplicado a todo salen
0 correctas; aplicado solo aquí, las 12 se quedan como estaban.

Resultado sobre 36 órdenes cortas (dos voces, tres niveles de ruido):

    al empezar               20/36
    tras tildes y prompt     28/36
    con la segunda pasada    33/36
"""
import sys
import threading
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import voice_engine  # noqa: E402
from tests import arnes  # noqa: E402


class MotorDePruebas(voice_engine.VoiceEngine):
    """
    Un VoiceEngine sin hardware que finge las lecturas de Whisper.

    `lecturas` es {hotwords_o_None: texto}: así se puede montar el caso
    "la primera lectura falla y la segunda acierta" sin audio real.
    """

    def __init__(self, lecturas, comprobar=None, hotwords="cancelar apagate"):
        self.whisper_modelo, self.whisper_computo = "small", "int8"
        self._whisper = object()          # ya "cargado"
        self._whisper_roto = False
        self._whisper_lock = threading.Lock()
        self.comprobar_orden = comprobar
        self.hotwords_ordenes = hotwords
        self.lecturas = lecturas
        self.pasadas = []

    def _cargar_whisper(self):
        return self._whisper

    def _pasada_whisper(self, modelo, muestras, hotwords=None):
        self.pasadas.append(hotwords)
        return self.lecturas[hotwords]


class AudioFalso:
    def get_raw_data(self, convert_rate=None, convert_width=None):
        return b"\0\0" * 1600


@pytest.fixture
def kalix():
    return arnes.nuevo_despachador()


class TestCuandoSeRelee:
    def test_el_eco_no_asciende_a_frase_de_corte_por_el_sesgo(self):
        motor = MotorDePruebas(
            {None: "aceite y sal", "cancelar apagate": "cancelar"},
            comprobar=lambda t: t == "cancelar")
        audio = AudioFalso()
        audio._kalix_contexto_eco = (["necesitas patatas huevos aceite y sal"], [])
        assert motor._transcribir_con_whisper(audio) == "aceite y sal"
        assert motor.pasadas == [None]

    @pytest.mark.parametrize("contexto", [
        (["necesitas patatas huevos aceite y sal"], []),
        ([], ["necesitas patatas huevos aceite y sal"]),
    ])
    def test_una_interrupcion_nueva_conserva_la_relectura(self, contexto):
        motor = MotorDePruebas(
            {None: "Ganza la", "cancelar apagate": "cancelar"},
            comprobar=lambda t: t == "cancelar")
        audio = AudioFalso()
        audio._kalix_contexto_eco = contexto
        assert motor._transcribir_con_whisper(audio) == "cancelar"
        assert motor.pasadas == [None, "cancelar apagate"]

    def test_el_contexto_no_se_hereda_en_la_siguiente_captura(self):
        motor = MotorDePruebas({None: "aceite y sal", "cancelar apagate": "cancelar"},
                               comprobar=lambda t: t == "cancelar")
        audio = AudioFalso()
        audio._kalix_contexto_eco = (["aceite y sal"], [])
        assert motor._transcribir_con_whisper(audio) == "aceite y sal"
        assert motor._transcribir_con_whisper(AudioFalso()) == "cancelar"

    def test_relee_si_es_corto_y_no_se_entiende(self):
        motor = MotorDePruebas(
            {None: "Ganza la", "cancelar apagate": "cancelar"},
            comprobar=lambda t: t == "cancelar")
        assert motor._transcribir_con_whisper(AudioFalso()) == "cancelar"
        assert motor.pasadas == [None, "cancelar apagate"]

    def test_no_relee_si_la_primera_ya_se_entiende(self):
        """Lo que ya funciona no se toca: el sesgo solo puede ascender."""
        motor = MotorDePruebas({None: "cancelar"}, comprobar=lambda t: True)
        assert motor._transcribir_con_whisper(AudioFalso()) == "cancelar"
        assert motor.pasadas == [None]

    def test_no_relee_el_dictado_libre(self):
        """
        Más de cuatro palabras es una frase, no una orden. Sesgarla hacia
        el vocabulario la destroza, y es justo lo que se quiere evitar.
        """
        largo = "cómo está el clima en Osaka Japón"
        motor = MotorDePruebas({None: largo}, comprobar=lambda t: False)
        assert motor._transcribir_con_whisper(AudioFalso()) == largo
        assert motor.pasadas == [None]

    def test_no_relee_si_no_hay_quien_compruebe(self):
        """
        Sin resolutor no se sabe si la primera acertó, así que releer
        sería tirar una moneda. Es también el estado por defecto: un
        VoiceEngine suelto se comporta como antes de este cambio.
        """
        motor = MotorDePruebas({None: "algo"}, comprobar=None)
        assert motor._transcribir_con_whisper(AudioFalso()) == "algo"
        assert motor.pasadas == [None]

    def test_no_relee_si_no_hay_vocabulario(self):
        motor = MotorDePruebas({None: "algo"}, comprobar=lambda t: False,
                               hotwords="")
        assert motor._transcribir_con_whisper(AudioFalso()) == "algo"
        assert motor.pasadas == [None]

    def test_texto_vacio_no_dispara_nada(self):
        motor = MotorDePruebas({None: ""}, comprobar=lambda t: False)
        assert motor._transcribir_con_whisper(AudioFalso()) == ""
        assert motor.pasadas == [None]


class TestQueSeQuedaConQue:
    def test_si_la_segunda_tampoco_se_entiende_gana_la_primera(self):
        """
        La relectura no puede empeorar nada. Si sesgada tampoco resuelve,
        se devuelve la lectura limpia: al menos es lo que se dijo.
        """
        motor = MotorDePruebas(
            {None: "hola qué tal", "cancelar apagate": "cancelar"},
            comprobar=lambda t: False)
        assert motor._transcribir_con_whisper(AudioFalso()) == "hola qué tal"

    def test_un_fallo_de_la_segunda_no_rompe_la_transcripcion(self):
        motor = MotorDePruebas({None: "algo raro"},
                               comprobar=lambda t: False)
        # falta la entrada de hotwords -> KeyError dentro de la segunda
        assert motor._transcribir_con_whisper(AudioFalso()) is None

    def test_un_resolutor_que_revienta_no_bloquea_la_escucha(self):
        def explota(_texto):
            raise RuntimeError("registro roto")

        motor = MotorDePruebas({None: "algo"}, comprobar=explota)
        assert motor._transcribir_con_whisper(AudioFalso()) == "algo"


class TestLoQueLePrestaElNucleo:
    """Las dos piezas que NeuralThread le da al motor de voz."""

    def test_reconoce_las_ordenes_de_verdad(self, kalix):
        for orden in ["cancelar", "apagate", "apágate", "confirmar",
                      "abre spotify", "qué hora es", "para"]:
            assert kalix._reconoce_orden(orden), orden

    def test_no_reconoce_lo_que_no_es_una_orden(self, kalix):
        for texto in ["Ganza la", "Con fin, hermano", "hola qué tal",
                      "quién fue Nikola Tesla", "", "   "]:
            assert not kalix._reconoce_orden(texto), texto

    def test_el_vocabulario_trae_las_criticas(self, kalix):
        vocabulario = kalix._vocabulario_de_ordenes()
        for palabra in ["cancelar", "apagate", "confirmar", "cállate",
                        "adelante", "para"]:
            assert palabra in vocabulario, palabra

    def test_el_vocabulario_no_trae_frases_largas(self, kalix):
        """
        El prompt de Whisper tiene tope de tokens, y las frases largas ya
        se transcriben bien: meterlas solo gasta sitio.
        """
        for trozo in kalix._vocabulario_de_ordenes().split():
            assert trozo
        assert "cierra el sistema" not in kalix._vocabulario_de_ordenes()

    def test_el_motor_queda_conectado_al_construir(self, kalix):
        assert kalix.voice.comprobar_orden is not None
        assert kalix.voice.hotwords_ordenes
