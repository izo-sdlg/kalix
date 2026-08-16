"""
Tests del umbral de escucha (PLAN_ANTIECO, Fase 1.0 y 1.0b).

El fallo que arreglan
---------------------
`Voice.energy_threshold` del Panel de Control se aplicaba al construir el
motor... y el arranque lo pisaba: `NeuralThread.run()` llamaba siempre a
`adjust_for_ambient_noise()`, que escribe `energy_threshold` sin mirar si
el ajuste dinámico está apagado. Con 500 puesto en el Panel, KALIX
escuchaba con 187.

No era un detalle. Con el umbral bajo, el eco de los propios altavoces
dispara la grabación, y de ahí salía el bucle. Medido con
`herramientas/medir_eco.py`, misma sala y mismo volumen:

    umbral 179   2,9 falsos comandos/min   3 de 6 frases cortadas por su eco
    umbral 500   0,0 falsos comandos/min   0 de 6

Y el segundo arreglo, el suelo: en modo automático no basta con calibrar
bien una vez, porque el ajuste dinámico de speech_recognition vuelve a
bajar el umbral hacia el ruido de la sala en CADA escucha. Por eso el
suelo se aplica en cada `listen()`.
"""
import sys
import types
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from voice_engine import VoiceEngine  # noqa: E402


def motor(umbral_manual=0, umbral_actual=100.0):
    """Un motor con lo justo para hablar del umbral, sin abrir nada."""
    voz = VoiceEngine.__new__(VoiceEngine)
    voz.umbral_manual = umbral_manual
    voz.recognizer = types.SimpleNamespace(
        energy_threshold=umbral_actual, dynamic_energy_threshold=True)
    return voz


class TestElSuelo:
    """Fase 1.0b: el modo automático no puede bajar del mínimo."""

    def test_sube_lo_que_esta_por_debajo(self):
        voz = motor(umbral_manual=0, umbral_actual=179.0)
        assert voz._aplicar_suelo_de_umbral() == VoiceEngine.UMBRAL_SOSPECHOSO
        assert voz.recognizer.energy_threshold == VoiceEngine.UMBRAL_SOSPECHOSO

    def test_no_toca_lo_que_ya_esta_por_encima(self):
        """
        El suelo es un mínimo, no un valor. Si la habitación es ruidosa y
        la calibración sube a 900, ahí se queda: bajarlo dejaría a KALIX
        disparándose con el ruido, que es el problema opuesto.
        """
        voz = motor(umbral_manual=0, umbral_actual=900.0)
        assert voz._aplicar_suelo_de_umbral() == 900.0

    def test_un_numero_puesto_a_mano_se_respeta_aunque_sea_bajo(self):
        """
        Es una decisión del usuario. Y ahí el ajuste dinámico está apagado,
        así que no se mueve solo: no hay nada de lo que protegerlo.
        """
        voz = motor(umbral_manual=150, umbral_actual=150.0)
        assert voz._aplicar_suelo_de_umbral() == 150.0
        assert voz.recognizer.energy_threshold == 150.0

    def test_existe_aunque_el_motor_se_construya_con_new(self):
        """
        La herramienta de medida construye motores con __new__. Si
        `umbral_manual` viviera solo en __init__, `listen()` reventaría con
        un AttributeError. Va en la CLASE justo por eso.
        """
        crudo = VoiceEngine.__new__(VoiceEngine)
        assert crudo.umbral_manual == 0


class TestCalibrarEntorno:
    """Fase 1.0: el arranque deja de pisar lo que el usuario puso."""

    def test_con_umbral_manual_no_calibra(self):
        voz = motor(umbral_manual=500, umbral_actual=500.0)
        voz.microphone = None   # si intentara calibrar, reventaría aquí

        calibrado, medido, efectivo = voz.calibrar_entorno()

        assert calibrado is False
        assert medido is None
        assert efectivo == 500.0

    def test_en_automatico_calibra_y_aplica_el_suelo(self):
        """
        El caso real: la habitación estaba callada, la calibración dio 179
        y hay que escuchar con el suelo, no con 179.
        """
        voz = motor(umbral_manual=0, umbral_actual=1000.0)
        voz.microphone = _MicroFalso()

        def calibrar(fuente, duration=1):
            voz.recognizer.energy_threshold = 179.0

        voz.recognizer.adjust_for_ambient_noise = calibrar

        calibrado, medido, efectivo = voz.calibrar_entorno()

        assert calibrado is True
        assert medido == 179.0, "hay que poder decir qué midió de verdad"
        assert efectivo == VoiceEngine.UMBRAL_SOSPECHOSO

    def test_si_la_sala_es_ruidosa_se_queda_lo_medido(self):
        voz = motor(umbral_manual=0, umbral_actual=100.0)
        voz.microphone = _MicroFalso()

        def calibrar(fuente, duration=1):
            voz.recognizer.energy_threshold = 640.0

        voz.recognizer.adjust_for_ambient_noise = calibrar

        calibrado, medido, efectivo = voz.calibrar_entorno()
        assert (calibrado, medido, efectivo) == (True, 640.0, 640.0)


class _MicroFalso:
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class TestElArranqueLoCuenta:
    """
    Un umbral que cambia a espaldas del usuario es exactamente lo que
    causó el problema. Así que se dice siempre: qué número, y de dónde
    sale.
    """

    @pytest.fixture
    def kalix(self):
        from tests import arnes
        despachador = arnes.nuevo_despachador()
        despachador.consola = []
        despachador.terminal_signal.connect(despachador.consola.append)
        return despachador

    def test_dice_que_respeta_el_del_panel(self, kalix):
        kalix._informar_del_umbral(False, None, 500.0)
        linea = " ".join(kalix.consola)
        assert "500" in linea and "Panel de Control" in linea

    def test_dice_cuando_el_suelo_entra_en_accion(self, kalix):
        """
        Es la contrapartida del suelo: si actúa, se ve. Sin esto sería
        lógica escondida —el Panel diría "Automático" y habría un mínimo
        invisible— que es la pega legítima que tiene esta solución.
        """
        kalix._informar_del_umbral(True, 179.0, 300.0)
        linea = " ".join(kalix.consola)
        assert "179" in linea and "300" in linea

    def test_en_el_caso_normal_tambien_dice_el_numero(self, kalix):
        kalix._informar_del_umbral(True, 640.0, 640.0)
        assert any("640" in l for l in kalix.consola)

    def test_un_fallo_al_informar_no_deja_a_kalix_sordo(self, kalix):
        """
        Esto se llama desde run(), que es el hilo que escucha. Un mensaje
        de diagnóstico no puede tumbarlo.
        """
        kalix._informar_del_umbral(True, None, "no soy un número")
        assert True  # no lanzó
