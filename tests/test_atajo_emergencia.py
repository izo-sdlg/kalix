"""
Tests del freno de emergencia (atajo global).

Es la única forma de parar a KALIX cuando el piloto automático le ha
tomado el teclado y el ratón: en ese momento no se puede escribir en la
barra de comandos ni fiarse de que el micrófono entienda "para" a la
primera. Por eso importa que la doble pulsación no se dispare sola -un
resbalón no debe cerrar la sesión- y que una combinación mal escrita se
detecte al arrancar en vez de dejar un freno fantasma.

No se toca el teclado: se llama a pulsar() directamente, que es el punto
por el que entra la pulsación real.
"""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from kalix_hotkeys import AtajoDeEmergencia, traducir_combinacion  # noqa: E402


class TestTraducirCombinacion:
    @pytest.mark.parametrize("escrito,pynput", [
        ("ctrl+shift+q", "<ctrl>+<shift>+q"),
        ("CTRL+ALT+K", "<ctrl>+<alt>+k"),
        ("ctrl + shift + q", "<ctrl>+<shift>+q"),
        ("win+shift+x", "<cmd>+<shift>+x"),
        ("ctrl+f12", "<ctrl>+<f12>"),
        ("ctrl+alt+supr", "<ctrl>+<alt>+<delete>"),
        ("alt+espacio", "<alt>+<space>"),
    ])
    def test_traduce_lo_que_escribe_el_usuario(self, escrito, pynput):
        assert traducir_combinacion(escrito) == pynput

    @pytest.mark.parametrize("malo", [
        "", None, "   ", "+", "ctrl+", "ctrl+patata", "ñandú+q",
    ])
    def test_lo_que_no_entiende_lo_dice(self, malo):
        """
        None y no una excepción: quien llama tiene que poder avisar de que
        no hay freno. Un freno que el usuario cree tener y no funciona es
        peor que no tenerlo.
        """
        assert traducir_combinacion(malo) is None

    @pytest.mark.parametrize("suelta", ["q", "f5", "shift"])
    def test_una_sola_tecla_se_rechaza(self, suelta):
        """
        Sin modificador, cualquier "q" que el usuario escribiera en
        cualquier programa dispararía el freno.
        """
        assert traducir_combinacion(suelta) is None


class Reloj:
    """Un reloj que avanza cuando se le dice, para probar la ventana."""

    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t

    def avanzar(self, segundos):
        self.t += segundos


@pytest.fixture
def atajo():
    """Un atajo montado a mano, sin arrancar el espía de teclado."""
    registro = {"frenos": 0, "apagados": 0}
    a = AtajoDeEmergencia(
        "ctrl+shift+q",
        al_frenar=lambda: registro.__setitem__("frenos", registro["frenos"] + 1),
        al_apagar=lambda: registro.__setitem__("apagados", registro["apagados"] + 1),
        ventana_doble=2.0,
    )
    a._reloj = Reloj()
    return a, registro


class TestDoblePulsacion:
    def test_una_pulsacion_frena_y_no_apaga(self, atajo):
        a, registro = atajo
        a.pulsar()
        assert registro == {"frenos": 1, "apagados": 0}

    def test_dos_seguidas_apagan(self, atajo):
        a, registro = atajo
        a.pulsar()
        a._reloj.avanzar(0.4)
        a.pulsar()
        assert registro == {"frenos": 1, "apagados": 1}

    def test_dos_separadas_son_dos_frenos(self, atajo):
        """El caso que protege de cerrar la sesión sin querer."""
        a, registro = atajo
        a.pulsar()
        a._reloj.avanzar(5.0)
        a.pulsar()
        assert registro == {"frenos": 2, "apagados": 0}

    def test_justo_en_el_borde_de_la_ventana(self, atajo):
        a, registro = atajo
        a.pulsar()
        a._reloj.avanzar(2.0)
        a.pulsar()
        assert registro["apagados"] == 1

    def test_pasada_la_ventana_ya_no_cuenta(self, atajo):
        a, registro = atajo
        a.pulsar()
        a._reloj.avanzar(2.01)
        a.pulsar()
        assert registro == {"frenos": 2, "apagados": 0}

    def test_tras_apagar_el_contador_se_reinicia(self, atajo):
        """
        Tres pulsaciones seguidas no son "apagar dos veces": la tercera
        vuelve a empezar como freno.
        """
        a, registro = atajo
        a.pulsar()
        a._reloj.avanzar(0.3)
        a.pulsar()
        a._reloj.avanzar(0.3)
        a.pulsar()
        assert registro == {"frenos": 2, "apagados": 1}

    def test_sin_funcion_de_apagado_siempre_frena(self):
        frenos = []
        a = AtajoDeEmergencia("ctrl+shift+q", al_frenar=lambda: frenos.append(1))
        a._reloj = Reloj()
        a.pulsar()
        a.pulsar()
        assert len(frenos) == 2


class TestArranque:
    def test_una_combinacion_mala_no_arranca_y_explica(self):
        a = AtajoDeEmergencia("ctrl+patata", al_frenar=lambda: None)
        assert a.arrancar() is False
        assert not a.activo
        assert "ctrl+patata" in a.motivo

    def test_detener_sin_haber_arrancado_no_revienta(self):
        AtajoDeEmergencia("ctrl+shift+q", al_frenar=lambda: None).detener()

    def test_excepcion_en_callback_no_se_propaga_al_hilo_listener(self):
        llamadas = []

        def falla():
            llamadas.append("freno")
            raise RuntimeError("error simulado")

        a = AtajoDeEmergencia("ctrl+shift+q", al_frenar=falla)
        a._reloj = Reloj()
        a.pulsar()
        a._reloj.avanzar(5.0)
        a.pulsar()
        assert llamadas == ["freno", "freno"]
