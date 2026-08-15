"""
Tests de la palabra de activación (Paso 7).

Lo que se prueba es la puerta, no el modelo acústico. Que openWakeWord
reconozca bien "hey jarvis" es cosa suya y ya viene entrenado; lo que
puede romperse aquí es el pegamento: cuándo se abre la puerta, qué pasa
si el modelo no carga, y que un fallo del detector no deje a KALIX sordo.

Ese último punto es el que importa. Una puerta que se atasca cerrada es
peor que no tener puerta: KALIX dejaría de responder a todo y sin
explicar por qué.
"""
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import wake_word  # noqa: E402
from wake_word import DetectorPalabraClave  # noqa: E402


class ModeloFalso:
    """Un openWakeWord de mentira, con la puntuación que le digamos."""

    def __init__(self, puntuaciones):
        self.puntuaciones = list(puntuaciones)
        self.reinicios = 0
        self.fotogramas = []

    def predict(self, fotograma):
        self.fotogramas.append(fotograma)
        valor = self.puntuaciones.pop(0) if self.puntuaciones else 0.0
        return {"hey_jarvis": valor}

    def reset(self):
        self.reinicios += 1


def detector_con(puntuaciones, umbral=0.5):
    detector = DetectorPalabraClave(umbral=umbral)
    detector._detector = ModeloFalso(puntuaciones)
    return detector


UN_FOTOGRAMA = np.zeros(wake_word.MUESTRAS_POR_FOTOGRAMA, dtype=np.int16)


class TestUmbral:
    def test_abre_al_superar_el_umbral(self):
        detector = detector_con([0.9])
        assert detector.escuchar(UN_FOTOGRAMA) is True

    def test_no_abre_por_debajo(self):
        detector = detector_con([0.3])
        assert detector.escuchar(UN_FOTOGRAMA) is False

    def test_el_umbral_justo_abre(self):
        assert detector_con([0.5], umbral=0.5).escuchar(UN_FOTOGRAMA) is True

    def test_un_umbral_alto_exige_más_certeza(self):
        """Subirlo es el remedio cuando se despierta sola."""
        detector = detector_con([0.7], umbral=0.9)
        assert detector.escuchar(UN_FOTOGRAMA) is False

    def test_guarda_la_ultima_puntuacion_para_poder_afinar(self):
        detector = detector_con([0.42])
        detector.escuchar(UN_FOTOGRAMA)
        assert detector.ultima_puntuacion == pytest.approx(0.42)


class TestFormatoDelAudio:
    def test_acepta_bytes_crudos_del_microfono(self):
        """source.stream.read() devuelve bytes, no un array."""
        detector = detector_con([0.9])
        crudo = UN_FOTOGRAMA.tobytes()
        assert detector.escuchar(crudo) is True
        assert detector._detector.fotogramas[0].dtype == np.int16


class TestReinicio:
    def test_reiniciar_limpia_el_contexto_del_modelo(self):
        """
        Sin esto, la misma palabra volvería a disparar la puerta en los
        fotogramas siguientes: el modelo arrastra un búfer de contexto.
        """
        detector = detector_con([0.9])
        detector.escuchar(UN_FOTOGRAMA)
        detector.reiniciar()
        assert detector._detector.reinicios == 1
        assert detector.ultima_puntuacion == 0.0


class TestCuandoFalla:
    def test_si_el_modelo_no_carga_la_puerta_queda_abierta(self, monkeypatch):
        """
        Preferimos KALIX escuchando de más a KALIX sordo. Una puerta
        atascada en cerrado no responde a nada y no explica por qué.
        """
        detector = DetectorPalabraClave()
        monkeypatch.setattr(
            detector, "cargar", lambda: None)

        assert detector.escuchar(UN_FOTOGRAMA) is False

    def test_un_fallo_al_analizar_desactiva_el_detector(self):
        class ModeloQueRevienta:
            def predict(self, fotograma):
                raise RuntimeError("onnx dijo que no")

        detector = DetectorPalabraClave()
        detector._detector = ModeloQueRevienta()

        assert detector.escuchar(UN_FOTOGRAMA) is False
        assert detector.disponible is False, (
            "tras un fallo debe marcarse como no disponible, para que "
            "voice_engine deje de consultarlo y siga escuchando sin puerta")

    def test_un_detector_roto_no_se_reintenta_en_bucle(self):
        detector = DetectorPalabraClave()
        detector._roto = True
        assert detector.cargar() is None
        assert detector.disponible is False
