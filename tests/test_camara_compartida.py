"""
Tests del dueño único de la webcam (PLAN_GESTOS, Fase 1).

Qué se blinda y por qué
-----------------------
En Windows con DirectShow, dos consumidores no pueden abrir la misma
cámara. Mientras el Modo Centinela fue el único interesado, eso no se
notaba: `VisionEngine` abría el dispositivo y lo retenía. En cuanto el
módulo de gestos pida fotogramas, uno de los dos se queda ciego, y cuál
depende de quién arranque primero.

Ese fallo no se detecta leyendo el código: hace falta una prueba que
compruebe la propiedad directamente, que es **un solo `VideoCapture` para
N consumidores**. Es el punto G6 del contrato.

Lo segundo que se blinda es que el centinela no cambie de comportamiento
(G2). `check_presence()` ya no lee del dispositivo, lo pide al bus; la
detección de rostros es la misma y tiene que seguir dando el mismo sí o no.

Sobre la cámara de mentira
--------------------------
Ninguno de estos tests toca una webcam. `CamaraCompartida` acepta una
función `abrir` que devuelve el capturador, y aquí se le pasa `CamaraFalsa`,
que cuenta cuántas veces la abrieron y si la soltaron. Una suite que
necesita una webcam conectada no se ejecuta en ningún sitio -ni en otro
portátil, ni en integración continua- y acaba desactivada.
"""
import sys
import threading
import time
import types
from pathlib import Path

import numpy as np
import pytest

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

from vision_engine import CamaraCompartida, VisionEngine  # noqa: E402


def test_lector_ocr_se_carga_al_pedirlo_y_se_reutiliza(monkeypatch):
    lector = object()
    creaciones = []
    doble = types.ModuleType("easyocr")

    def crear_lector(idiomas):
        creaciones.append(idiomas)
        return lector

    doble.Reader = crear_lector
    monkeypatch.setitem(sys.modules, "easyocr", doble)
    vision = VisionEngine(precargar_ocr=False)

    assert not creaciones
    assert vision._get_reader() is lector
    assert vision._get_reader() is lector
    assert creaciones == [["es", "en"]]


class CamaraFalsa:
    """Un VideoCapture de mentira que se deja interrogar."""

    def __init__(self, abre=True, falla_desde=None, tono=7):
        self.abre = abre
        self.falla_desde = falla_desde
        self.tono = tono
        self.lecturas = 0
        self.liberada = False

    def isOpened(self):
        return self.abre and not self.liberada

    def read(self):
        self.lecturas += 1
        if self.falla_desde is not None and self.lecturas >= self.falla_desde:
            return False, None
        marco = np.full((8, 8, 3), self.tono, dtype=np.uint8)
        return True, marco

    def release(self):
        self.liberada = True


class Fabrica:
    """Lleva la cuenta de cuántos dispositivos se han abierto de verdad."""

    def __init__(self, **kw):
        self.kw = kw
        self.abiertas = []

    def __call__(self):
        cam = CamaraFalsa(**self.kw)
        self.abiertas.append(cam)
        return cam


def esperar_hasta(condicion, limite=3.0):
    """Sondea en vez de dormir a ciegas: menos frágil y más rápido."""
    fin = time.time() + limite
    while time.time() < fin:
        if condicion():
            return True
        time.sleep(0.01)
    return False


@pytest.fixture
def fabrica():
    return Fabrica()


@pytest.fixture
def bus(fabrica):
    cam = CamaraCompartida(fps_minimo=50, calentamiento=0, abrir=fabrica)
    yield cam
    for nombre in cam.suscriptores:
        cam.cancelar(nombre)


class TestUnSoloDueno:
    def test_dos_consumidores_comparten_un_dispositivo(self, bus, fabrica):
        """
        La propiedad que da nombre a la fase. Antes cada uno abría el suyo
        y el segundo se quedaba ciego.
        """
        bus.suscribir("centinela", fps=5)
        bus.suscribir("gestos", fps=15)
        assert esperar_hasta(lambda: bus.ultimo_fotograma(espera=0.5) is not None)

        assert len(fabrica.abiertas) == 1
        assert bus.suscriptores == ["centinela", "gestos"]
        # Los dos ven imagen, no solo el que llegó primero.
        assert bus.ultimo_fotograma(espera=0.5) is not None
        assert bus.ultimo_fotograma(espera=0.5) is not None

    def test_se_abre_con_el_primero_y_se_suelta_con_el_ultimo(self, bus, fabrica):
        bus.suscribir("centinela")
        assert esperar_hasta(lambda: len(fabrica.abiertas) == 1)
        assert bus.activa

        bus.suscribir("gestos")
        bus.cancelar("centinela")
        # Queda uno: la cámara sigue abierta.
        assert bus.activa
        assert not fabrica.abiertas[0].liberada

        bus.cancelar("gestos")
        assert esperar_hasta(lambda: fabrica.abiertas[0].liberada)
        assert not bus.activa

    def test_suscribirse_dos_veces_no_abre_una_segunda_camara(self, bus, fabrica):
        """
        El centinela se activa y se desactiva varias veces por sesión, y
        kalix_neural llama a start_camera() sin comprobar nada.
        """
        bus.suscribir("centinela")
        assert esperar_hasta(lambda: bus.activa)
        bus.suscribir("centinela")
        bus.suscribir("centinela", fps=20)
        assert len(fabrica.abiertas) == 1
        assert bus.suscriptores == ["centinela"]

    def test_cancelar_a_alguien_que_no_estaba_no_revienta(self, bus):
        bus.cancelar("fantasma")
        assert not bus.activa


class TestCadencia:
    def test_manda_el_que_mas_pide(self, bus):
        bus.suscribir("centinela", fps=5)
        assert bus.fps_objetivo == 5
        bus.suscribir("gestos", fps=15)
        assert bus.fps_objetivo == 15
        # Y al irse el exigente, se vuelve a la cadencia barata.
        bus.cancelar("gestos")
        assert bus.fps_objetivo == 5

    def test_sin_nadie_cae_al_minimo(self, bus):
        assert bus.fps_objetivo == 50


class TestFotogramas:
    def test_devuelve_una_copia_y_no_el_original(self, bus):
        """
        Dos consumidores mirando el mismo array se pisan: si el de gestos
        dibuja el esqueleto encima, el centinela busca caras sobre el
        dibujo.
        """
        bus.suscribir("centinela")
        primero = bus.ultimo_fotograma()
        assert primero is not None
        primero[:] = 255

        segundo = bus.ultimo_fotograma()
        assert segundo is not None
        assert not np.array_equal(primero, segundo)

    def test_un_fotograma_rancio_se_descarta(self, bus):
        bus.suscribir("centinela")
        assert esperar_hasta(lambda: bus.ultimo_fotograma(espera=0.5) is not None)
        bus.cancelar("centinela")  # el hilo para; el sello deja de avanzar

        time.sleep(0.05)
        assert bus.ultimo_fotograma(espera=0.2, antiguedad_maxima=0.01) is None

    def test_una_camara_que_no_abre_no_cuelga_a_nadie(self):
        """
        Lo importante es el timeout: si `ultimo_fotograma` se quedara
        esperando para siempre, el hilo del centinela se congelaría y con
        él la vigilancia entera.
        """
        bus = CamaraCompartida(calentamiento=0, abrir=Fabrica(abre=False))
        bus.suscribir("centinela")
        inicio = time.time()
        assert bus.ultimo_fotograma(espera=2.0) is None
        assert time.time() - inicio < 1.5, "no debería agotar la espera entera"
        assert bus.error is not None
        bus.cancelar("centinela")

    def test_una_camara_que_deja_de_dar_imagen_se_rinde_y_suelta(self):
        """
        Un fotograma perdido pasa. Una webcam desenchufada no: sin esto el
        bucle giraría para siempre sirviendo la misma imagen vieja y el
        centinela creería que sigue viendo.
        """
        fabrica = Fabrica(falla_desde=3)
        bus = CamaraCompartida(fps_minimo=200, calentamiento=0, abrir=fabrica)
        bus.suscribir("centinela")
        assert esperar_hasta(lambda: fabrica.abiertas[0].liberada, limite=5.0)
        assert bus.error is not None
        bus.cancelar("centinela")

    def test_el_hilo_no_sobrevive_al_ultimo_consumidor(self, bus):
        """Un hilo huérfano dejaría la webcam tomada hasta cerrar KALIX."""
        bus.suscribir("centinela")
        assert esperar_hasta(lambda: bus.activa)
        bus.cancelar("centinela")
        vivos = [h.name for h in threading.enumerate()]
        assert "camara-compartida" not in vivos


class TestElCentinelaSigueIgual:
    """G2 del contrato: la vigilancia no puede degradarse."""

    @pytest.fixture
    def vision(self, fabrica):
        bus = CamaraCompartida(fps_minimo=50, calentamiento=0, abrir=fabrica)
        motor = VisionEngine(precargar_ocr=False, camara=bus)
        yield motor
        motor.stop_camera()

    def test_start_camera_suscribe_al_centinela(self, vision, fabrica):
        vision.start_camera()
        assert esperar_hasta(lambda: len(fabrica.abiertas) == 1)
        assert vision.camara.suscriptores == ["centinela"]

    def test_stop_camera_suelta_el_dispositivo(self, vision, fabrica):
        vision.start_camera()
        assert esperar_hasta(lambda: len(fabrica.abiertas) == 1)
        vision.stop_camera()
        assert esperar_hasta(lambda: fabrica.abiertas[0].liberada)

    def test_check_presence_abre_la_camara_si_nadie_lo_hizo(self, vision, fabrica):
        """
        kalix_neural llama a start_camera() antes del bucle, pero
        check_presence() siempre supo arrancar sola y tiene que seguir
        sabiendo.
        """
        assert vision.check_presence() is False  # un cuadro liso no tiene caras
        assert len(fabrica.abiertas) == 1

    def test_sin_fotograma_dice_que_no_hay_nadie(self, vision):
        """
        False y no una excepción: el bucle del centinela llama a esto cada
        tres segundos y una excepción mataría el hilo de vigilancia.
        """
        vision.camara = CamaraCompartida(calentamiento=0, abrir=Fabrica(abre=False))
        assert vision.check_presence() is False

    def test_el_fotograma_del_bus_llega_entero_al_detector(self, vision):
        """
        Lo que cambió en la Fase 1 es de dónde sale el fotograma, no cómo
        se buscan las caras. Este test vigila justo esa tubería: que al
        cascade le llegue la imagen del bus convertida a gris, con los
        mismos parámetros de siempre, y que su respuesta sea la que
        check_presence devuelve.

        Se usa un cascade de mentira en vez de una foto con una cara
        porque la única captura de referencia del repositorio
        -kalix_debug_camara.jpg- no tiene ninguna cara detectable, y un
        test que solo sabe saltarse no vigila nada.
        """
        visto = {}

        class CascadeFalso:
            def __init__(self, devuelve):
                self.devuelve = devuelve

            def detectMultiScale(self, gris, **kw):
                visto["gris"] = gris
                visto["kw"] = kw
                return self.devuelve

        vision.face_cascade = CascadeFalso([(1, 2, 3, 4)])
        assert vision.check_presence() is True

        # CamaraFalsa da 8x8 en color; al cascade tiene que llegar en gris.
        assert visto["gris"].shape == (8, 8)
        # Y con los parámetros originales, que son parte del contrato G2.
        assert visto["kw"]["scaleFactor"] == 1.1
        assert visto["kw"]["minNeighbors"] == 4
        assert visto["kw"]["minSize"] == (60, 60)

        # Sin rostros, la respuesta se invierte: no hay nada más decidiendo.
        vision.face_cascade = CascadeFalso([])
        assert vision.check_presence() is False
