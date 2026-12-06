"""
Tests de la calibración contra la propia voz (PLAN_ANTIECO, Fase 1.0c).

Qué arregla
-----------
Todo lo demás calibra contra el SILENCIO de la habitación, y el silencio
no es lo que hay que superar: lo que hay que superar es el eco de los
propios altavoces. Medir una cosa para protegerse de la otra obliga a
adivinar la distancia entre ambas — y esa distancia es el suelo de 300
que hay hoy, un número que funciona en esta sala y del que nadie sabe si
funciona en la siguiente.

Aquí no se adivina: KALIX habla, se escucha, y el umbral sale de lo que
de verdad le vuelve por el micrófono.

La aritmética que se prueba
---------------------------
La puerta que un sonido tiene que cruzar MIENTRAS KALIX habla no es el
umbral, es `umbral * UMBRAL_MULTIPLICADOR_HABLANDO`. Por eso se propone
`eco * 0.75`: así la puerta queda en `eco * 1.5` — un 50% por encima del
eco — sin subir el umbral en reposo hasta el nivel de los altavoces, que
obligaría a hablarle fuerte incluso con KALIX callado.
"""
import sys
import threading
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from voice_engine import VoiceEngine  # noqa: E402


class FuenteFalsa:
    """
    Un micrófono que devuelve el nivel que le pidan en cada momento.

    El nivel se consulta al llamar, no se saca de una lista: lo que se
    quiere reproducir es "en silencio entra esto, mientras KALIX habla
    entra esto otro", y eso depende del ESTADO, no de cuántas lecturas se
    lleven hechas. La primera versión iba por lista y la fase de silencio
    -que lee todo lo rápido que puede durante un segundo- se comía los
    valores del eco antes de llegar a él.
    """

    CHUNK = 1024
    SAMPLE_WIDTH = 2

    def __init__(self, nivel_ahora):
        self.nivel_ahora = nivel_ahora
        self.stream = self

    def read(self, tamano):
        import struct
        # Un micrófono de verdad tarda lo que dura el trozo en dártelo.
        # Sin esta espera el bucle de medición gira decenas de miles de
        # veces por segundo y los tests tardan más que la medición real.
        time.sleep(0.005)
        # El RMS de una señal constante es su propio valor absoluto.
        muestra = int(self.nivel_ahora())
        return struct.pack("<%dh" % tamano, *([muestra] * tamano))

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class VozDeLaboratorio(VoiceEngine):
    """Un motor que "habla" sin altavoces y "oye" lo que le digamos."""

    def __init__(self, silencio=40, eco=600, pico=None,
                 segundos_hablando=0.2):
        self.habilitada = True
        self.is_speaking = False
        self.is_playing = False
        self.nivel_silencio = silencio
        self.nivel_eco = eco
        self.pico = pico            # un chasquido cada 20 lecturas
        self._lecturas_hablando = 0
        self.microphone = FuenteFalsa(self._nivel_ahora)
        self._segundos_hablando = segundos_hablando
        self.dichas = []

    def _nivel_ahora(self):
        if not self.is_playing:
            return self.nivel_silencio
        self._lecturas_hablando += 1
        if self.pico and self._lecturas_hablando % 20 == 0:
            return self.pico
        return self.nivel_eco

    def speak_blocking(self, texto):
        self.dichas.append(texto)
        self.is_speaking = True
        self.is_playing = True
        time.sleep(self._segundos_hablando)
        self.is_speaking = False
        self.is_playing = False


class TestLaAritmetica:
    """
    Lo que se propone, y por qué ese número y no otro.
    """

    def test_el_umbral_deja_el_eco_por_debajo_de_la_puerta(self):
        voz = VozDeLaboratorio(silencio=40, eco=800)
        resultado = voz.calibrar_contra_mi_voz("hola", segundos_de_ruido=0.05)

        eco = resultado["eco"]
        puerta = resultado["propuesto"] * VoiceEngine.UMBRAL_MULTIPLICADOR_HABLANDO

        assert puerta > eco, (
            "el umbral propuesto deja el eco por encima de la puerta: "
            "KALIX se seguiría oyendo a sí mismo")
        assert puerta == pytest.approx(eco * 1.5, rel=0.05)

    def test_el_umbral_en_reposo_no_sube_hasta_los_altavoces(self):
        """
        Proponer el eco entero saldría caro por el otro lado: habría que
        hablarle fuerte incluso con KALIX callado, cuando no hay ningún
        eco del que protegerse.
        """
        voz = VozDeLaboratorio(silencio=40, eco=800)
        resultado = voz.calibrar_contra_mi_voz("hola", segundos_de_ruido=0.05)
        assert resultado["propuesto"] < resultado["eco"]

    def test_nunca_baja_del_suelo(self):
        """Con unos altavoces muy flojos, manda el suelo de siempre."""
        voz = VozDeLaboratorio(silencio=10, eco=60)
        resultado = voz.calibrar_contra_mi_voz("hola", segundos_de_ruido=0.05)
        assert resultado["propuesto"] == VoiceEngine.UMBRAL_SOSPECHOSO

    def test_una_sala_ruidosa_tambien_levanta_el_umbral(self):
        """
        Si el ruido de fondo es más alto que el eco -auriculares en una
        sala con jaleo- manda el ruido: el umbral tiene que estar por
        encima de las dos cosas.
        """
        voz = VozDeLaboratorio(silencio=900, eco=100)
        resultado = voz.calibrar_contra_mi_voz("hola", segundos_de_ruido=0.05)
        assert resultado["propuesto"] > resultado["ruido"]

    def test_un_chasquido_no_dispara_el_umbral(self):
        """
        Se toma el percentil 90 y no el máximo: con el máximo, una sílaba
        fuerte o un golpe dejaría el umbral alto para siempre y KALIX
        pasaría a ignorarte.
        """
        con_pico = VozDeLaboratorio(silencio=40, eco=500, pico=4000)
        sin_pico = VozDeLaboratorio(silencio=40, eco=500)

        assert (con_pico.calibrar_contra_mi_voz("hola",
                                                segundos_de_ruido=0.05)["propuesto"]
                == sin_pico.calibrar_contra_mi_voz("hola",
                                                   segundos_de_ruido=0.05)["propuesto"])


class TestLoQueNoSePuedeMedir:
    """Cuando no se puede, hay que poder decir por qué."""

    def test_con_la_voz_desactivada_lo_dice(self):
        voz = VozDeLaboratorio(silencio=40, eco=40)
        voz.habilitada = False
        with pytest.raises(RuntimeError, match="desactivada"):
            voz.calibrar_contra_mi_voz("hola")

    def test_si_nunca_llega_a_sonar_lo_dice(self, monkeypatch):
        """
        Sin internet, edge-tts no devuelve audio y KALIX no llega a hablar.
        Proponer un umbral con eso sería proponerlo a partir del silencio,
        que es justo lo que esta función viene a no hacer.
        """
        voz = VozDeLaboratorio(silencio=40, eco=40)
        monkeypatch.setattr(voz, "speak_blocking", lambda texto: None)
        monkeypatch.setattr(VoiceEngine, "FRASE_DE_CALIBRACION", "hola")

        with pytest.raises(RuntimeError, match="no llegué a sonar"):
            voz.calibrar_contra_mi_voz(segundos_de_ruido=0.05,
                                       espera_maxima=0.2)

    def test_espera_a_que_suene_de_verdad(self):
        """
        Entre encargar la frase y oírla está la generación del MP3, que
        depende de la red. Medir sin esperar mediría el silencio.
        """
        assert VoiceEngine.SEGUNDOS_ESPERANDO_A_SONAR >= 10


class TestHablaDeVerdad:
    def test_dice_su_frase_de_calibracion(self):
        voz = VozDeLaboratorio(silencio=40, eco=600)
        voz.calibrar_contra_mi_voz()
        assert voz.dichas == [VoiceEngine.FRASE_DE_CALIBRACION]

    def test_la_frase_avisa_de_que_no_hay_que_hablar(self):
        """
        Si el usuario contesta mientras se mide, su voz entra en el eco y
        el umbral sale alto de más.
        """
        assert "silencio" in VoiceEngine.FRASE_DE_CALIBRACION.lower()

    def test_no_deja_el_hilo_de_habla_suelto(self):
        antes = threading.active_count()
        voz = VozDeLaboratorio(silencio=40, eco=600)
        voz.calibrar_contra_mi_voz("hola")
        time.sleep(0.2)
        assert threading.active_count() <= antes
