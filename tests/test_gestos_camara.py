"""
Tests del puente entre la cámara y el intérprete (PLAN_GESTOS, Fase 2).

Qué se vigila aquí
------------------
El intérprete ya tiene sus propios tests: esto no vuelve a comprobar
umbrales ni antirrebote. Lo que se vigila es el puente, que es donde están
los fallos que ningún test de lógica vería:

  1. **La traducción.** `hand_landmarks`, `gestures` y `handedness` van en
     paralelo, y atribuir el gesto de una mano a la otra es exactamente lo
     que rompería el candado.
  2. **La cámara se suelta.** El bucle es un consumidor más de la
     `CamaraCompartida`. Si se da de baja mal, la webcam queda tomada
     hasta cerrar KALIX y el centinela deja de ver: es G6 del contrato.
  3. **Nada tumba el hilo.** Un manejador que revienta al otro lado de la
     señal de Qt no puede llevarse por delante el bucle y dejar los gestos
     apagados en silencio.

Sin MediaPipe: el detector se inyecta. Construir el de verdad exige el
modelo de 8 MB en disco y tarda un segundo largo, y ninguna de las tres
cosas de arriba necesita el clasificador real.
"""
import sys
import threading
import time
import types
import numpy as np
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

from gestos_camara import BucleDeGestos, manos_desde_resultado  # noqa: E402
from gestos_engine import InterpreteDeGestos  # noqa: E402


def punto(x, y=0.5):
    return types.SimpleNamespace(x=x, y=y)


def categoria(nombre, score):
    return types.SimpleNamespace(category_name=nombre, score=score)


def resultado(manos):
    """`manos` es [(nombre_gesto, score, lado, x_muneca), ...]."""
    return types.SimpleNamespace(
        hand_landmarks=[[punto(x)] * 21 for _, _, _, x in manos],
        gestures=[[categoria(n, s)] for n, s, _, _ in manos],
        handedness=[[categoria(l, 0.9)] for _, _, l, _ in manos],
    )


class CamaraFalsa:
    """Una CamaraCompartida de mentira que se deja interrogar."""

    def __init__(self, marco=None):
        self.marco = np.zeros((8, 8, 3), dtype=np.uint8) if marco is None else marco
        self.suscritos = []
        self.bajas = []

    def suscribir(self, nombre, fps=None):
        self.suscritos.append((nombre, fps))

    def cancelar(self, nombre):
        self.bajas.append(nombre)

    def ultimo_fotograma(self, espera=3.0, antiguedad_maxima=None):
        return self.marco


def esperar_hasta(condicion, limite=3.0):
    fin = time.time() + limite
    while time.time() < fin:
        if condicion():
            return True
        time.sleep(0.01)
    return False


class TestTraduccion:
    def test_cada_mano_se_queda_con_su_gesto(self):
        """
        Si las tres listas se desalinearan, la mano de la palma recibiría
        el gesto de la otra y el candado se armaría con el puño.
        """
        manos = manos_desde_resultado(
            resultado([("Open_Palm", 0.93, "Left", 0.3),
                       ("Closed_Fist", 0.81, "Right", 0.7)]))
        assert [m.gesto for m in manos] == ["Open_Palm", "Closed_Fist"]
        assert [m.confianza for m in manos] == [0.93, 0.81]
        assert [m.lado for m in manos] == ["Left", "Right"]
        assert manos[0].muneca[0] == 0.3
        assert manos[1].muneca[0] == 0.7

    def test_sin_clasificador_las_manos_siguen_llegando(self):
        """El detector de solo puntos no rellena `gestures`."""
        res = types.SimpleNamespace(
            hand_landmarks=[[punto(0.5)] * 21], gestures=[], handedness=[])
        manos = manos_desde_resultado(res)
        assert len(manos) == 1
        assert manos[0].gesto == "None"
        assert manos[0].confianza == 0.0

    def test_un_resultado_vacio_da_una_lista_vacia(self):
        vacio = types.SimpleNamespace(hand_landmarks=[], gestures=[], handedness=[])
        assert manos_desde_resultado(vacio) == []
        assert manos_desde_resultado(types.SimpleNamespace()) == []


class DetectorFalso:
    """Devuelve siempre lo mismo y cuenta las llamadas."""

    def __init__(self, salida=None):
        self.salida = salida or types.SimpleNamespace(
            hand_landmarks=[], gestures=[], handedness=[])
        self.llamadas = 0
        self.cerrado = False

    def recognize_for_video(self, imagen, ms):
        self.llamadas += 1
        return self.salida

    def close(self):
        self.cerrado = True


@pytest.fixture
def bucle_de_prueba():
    """Un bucle que no toca MediaPipe ni convierte imágenes."""
    def construir(interprete=None, al_emitir=None, detector=None):
        det = detector or DetectorFalso()
        b = BucleDeGestos(
            camara=CamaraFalsa(),
            al_emitir=al_emitir or (lambda i: None),
            fps=60,
            interprete=interprete or InterpreteDeGestos(),
            crear_detector=lambda: det)
        b._a_imagen = lambda marco: marco   # sin cv2 ni mediapipe
        b._detector = det
        return b
    return construir


class TestCicloDeVida:
    def test_no_anuncia_activacion_si_falla_la_primera_inferencia(self):
        class DetectorRoto(DetectorFalso):
            def recognize_for_video(self, imagen, ms):
                raise RuntimeError("inferencia rota")
        camara = CamaraFalsa()
        b = BucleDeGestos(camara, lambda i: None, crear_detector=DetectorRoto)
        b._a_imagen = lambda marco: marco
        with pytest.raises(RuntimeError, match="inferencia rota"):
            b.arrancar()
        b.parar()
        assert camara.bajas == ["gestos"]

    def test_notifica_estado_sin_repetirlo_por_fotograma(self):
        estados = []
        b = BucleDeGestos(CamaraFalsa(), lambda i: None,
                          interprete=InterpreteDeGestos(exigir_candado=True),
                          crear_detector=DetectorFalso, al_estado=estados.append, fps=100)
        b._a_imagen = lambda marco: marco
        b.arrancar()
        try:
            assert esperar_hasta(lambda: estados == ["esperando_llave"])
        finally:
            b.parar()
        assert estados == ["esperando_llave", "apagado"]

    def test_se_suscribe_a_la_camara_con_sus_fps(self, bucle_de_prueba):
        b = bucle_de_prueba()
        b.arrancar()
        try:
            assert esperar_hasta(lambda: b.camara.suscritos)
            assert b.camara.suscritos == [("gestos", 60)]
        finally:
            b.parar()

    def test_al_parar_suelta_la_camara(self, bucle_de_prueba):
        """G6: si no se da de baja, la webcam queda tomada."""
        b = bucle_de_prueba()
        b.arrancar()
        assert esperar_hasta(lambda: b.camara.suscritos)
        b.parar()
        assert "gestos" in b.camara.bajas
        assert not b.activo

    def test_cierra_el_detector_al_terminar(self, bucle_de_prueba):
        b = bucle_de_prueba()
        b.arrancar()
        assert esperar_hasta(lambda: b._detector.llamadas > 0)
        b.parar()
        assert esperar_hasta(lambda: b._detector.cerrado)

    def test_arrancar_dos_veces_no_monta_dos_hilos(self, bucle_de_prueba):
        b = bucle_de_prueba()
        b.arrancar()
        assert esperar_hasta(lambda: b.activo)
        b.arrancar()
        try:
            vivos = [h for h in threading.enumerate() if h.name == "gestos"]
            assert len(vivos) == 1
        finally:
            b.parar()

    def test_parar_sin_haber_arrancado_no_revienta(self, bucle_de_prueba):
        bucle_de_prueba().parar()

    def test_si_el_detector_no_se_puede_crear_arrancar_lo_levanta(self):
        """
        Falta el modelo: hay que enterarse EN arrancar(), no después.

        El trabajo de verdad -cargar 8 MB de modelo, abrir la cámara- pasa
        en el hilo, así que arrancar() volvía siempre sin error y KALIX
        anunciaba "gestos activados" antes de que nada hubiera arrancado.
        El usuario veía unos gestos que no responden en vez de un fichero
        que falta, que son dos problemas muy distintos de diagnosticar.
        """
        camara = CamaraFalsa()

        def explota():
            raise FileNotFoundError("no está el .task")

        b = BucleDeGestos(camara=camara, al_emitir=lambda i: None,
                          crear_detector=explota)
        with pytest.raises(RuntimeError, match="no está el .task"):
            b.arrancar()
        assert camara.suscritos == []  # no hubo alta: no se quita otra suscripción

    def test_arrancar_no_vuelve_antes_de_que_haya_camara(self, bucle_de_prueba):
        """Si vuelve diciendo que sí, la suscripción ya tiene que existir."""
        b = bucle_de_prueba()
        b.arrancar()
        try:
            assert b.camara.suscritos == [("gestos", 60)]
        finally:
            b.parar()


class TestEmision:
    def test_lo_que_emite_el_interprete_llega_a_quien_escucha(self, bucle_de_prueba):
        recibido = []

        class InterpreteFijo(InterpreteDeGestos):
            def observar(self, manos, ahora):
                return ["gesto_clic"]

        b = bucle_de_prueba(interprete=InterpreteFijo(), al_emitir=recibido.append)
        b.arrancar()
        try:
            assert esperar_hasta(lambda: len(recibido) >= 3)
            assert set(recibido) == {"gesto_clic"}
        finally:
            b.parar()

    def test_un_manejador_que_revienta_no_tumba_el_bucle(self, bucle_de_prueba):
        """
        El manejador está al otro lado de una señal de Qt, así que puede
        fallar. Si se llevara el hilo por delante, los gestos se apagarían
        solos y con la cámara todavía suscrita.
        """
        veces = {"n": 0}

        def malo(intencion):
            veces["n"] += 1
            raise RuntimeError("boom")

        class InterpreteFijo(InterpreteDeGestos):
            def observar(self, manos, ahora):
                return ["gesto_clic"]

        b = bucle_de_prueba(interprete=InterpreteFijo(), al_emitir=malo)
        b.arrancar()
        try:
            assert esperar_hasta(lambda: veces["n"] >= 3)
            assert b.activo, "el bucle tenia que haber sobrevivido"
            assert b.error is None
        finally:
            b.parar()

    def test_sin_fotograma_no_se_llama_al_detector(self, bucle_de_prueba):
        b = bucle_de_prueba()
        b.camara.marco = None
        with pytest.raises(RuntimeError, match="no estuvieron listos"):
            b.arrancar(espera=0.05)
        try:
            time.sleep(0.2)
            assert b._detector.llamadas == 0
        finally:
            b.parar()

    def test_timestamp_ms_es_monotono_con_reloj_congelado(self, monkeypatch):
        import gestos_camara

        timestamps = []

        class CamaraConSello(CamaraFalsa):
            def __init__(self):
                super().__init__()
                self.n = 0

            def ultimo_fotograma_con_sello(self, espera=3.0, antiguedad_maxima=None):
                self.n += 1
                return self.marco, float(self.n)

        class DetectorMarca(DetectorFalso):
            def recognize_for_video(self, imagen, ms):
                timestamps.append(ms)
                return super().recognize_for_video(imagen, ms)

        monkeypatch.setattr(gestos_camara.time, "perf_counter", lambda: 100.0)
        b = BucleDeGestos(CamaraConSello(), lambda i: None, fps=100, crear_detector=DetectorMarca)
        b._a_imagen = lambda marco: marco
        b.arrancar()
        try:
            assert esperar_hasta(lambda: len(timestamps) >= 5)
        finally:
            b.parar()
        assert len(timestamps) >= 5
        assert all(b > a for a, b in zip(timestamps, timestamps[1:]))
