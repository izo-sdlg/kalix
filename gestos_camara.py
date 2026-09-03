"""
Une la cámara compartida con el intérprete de gestos (Fase 2).

Este módulo es el único que sabe de MediaPipe. A un lado tiene la
`CamaraCompartida` de [vision_engine.py](vision_engine.py), al otro el
`InterpreteDeGestos` de [gestos_engine.py](gestos_engine.py), y su trabajo
es traducir entre los dos y llamar a alguien cuando sale una intención.

Está separado del intérprete a propósito: el intérprete es donde vive toda
la lógica -umbrales, histéresis, antirrebote- y tiene que poder probarse
fabricando manos, sin webcam ni modelos de 16 MB. Si MediaPipe estuviera
dentro de él, sus 29 tests necesitarían una cámara.

Sobre los 15 fotogramas por segundo
-----------------------------------
No es un ajuste que se decida al final. A 30 fps la inferencia cuesta 34%
de un núcleo con una mano y 60% con dos, y ese núcleo lo quieren Whisper y
EasyOCR. A 15 se queda en la mitad y los gestos discretos no notan la
diferencia: el pellizco más rápido dura bastante más de 66 ms.

Sobre el hilo
-------------
El bucle corre en su propio hilo y `al_emitir` se llama desde ahí. Quien lo
use tiene que reenviar a su hilo de interfaz lo que toque -en KALIX, con
una señal de Qt-: tocar widgets desde aquí revienta la aplicación. Es la
misma regla que ya documenta kalix_hotkeys.py.
"""
import threading
import time
from pathlib import Path

import kalix_console  # noqa: F401
from gestos_engine import InterpreteDeGestos, Mano

#: Nombre con el que los gestos figuran en la cámara compartida.
CONSUMIDOR = "gestos"

#: Dónde vive el modelo del clasificador. Lo baja la sonda:
#:     venv\\Scripts\\python.exe herramientas/probar_gestos.py --descargar
#:
#: Absoluta y no relativa a proposito: KALIX no siempre arranca desde la
#: carpeta del proyecto -un acceso directo, el ejecutable empaquetado-, y
#: una ruta relativa fallaria ahi con un "no encuentro el modelo" que
#: parece que falta el fichero cuando lo que falla es el directorio.
RUTA_MODELO = str(Path(__file__).resolve().parent / "modelos" / "gesture_recognizer.task")


def manos_desde_resultado(resultado):
    """
    Traduce lo que devuelve MediaPipe a la lista de `Mano` del intérprete.

    Las coordenadas ya vienen normalizadas a 0..1, que es justo lo que
    espera el intérprete, así que no hay que saber el tamaño del fotograma.

    Las listas `hand_landmarks`, `gestures` y `handedness` van en paralelo:
    el elemento i de cada una es la misma mano. Se accede con guardas
    porque `gestures` viene vacía si se usó el detector de puntos en vez
    del clasificador.
    """
    puntos_por_mano = getattr(resultado, "hand_landmarks", None) or []
    gestos = getattr(resultado, "gestures", None) or []
    lados = getattr(resultado, "handedness", None) or []

    manos = []
    for i, puntos in enumerate(puntos_por_mano):
        nombre, confianza = "None", 0.0
        if i < len(gestos) and gestos[i]:
            nombre = gestos[i][0].category_name
            confianza = gestos[i][0].score
        lado = None
        if i < len(lados) and lados[i]:
            lado = lados[i][0].category_name
        manos.append(Mano([(p.x, p.y) for p in puntos], nombre, confianza, lado))
    return manos


class BucleDeGestos:
    """
    El hilo que mira la cámara y emite intenciones.

    Arrancarlo NO enciende nada por sí solo: se suscribe a la cámara
    compartida, y si el Modo Centinela ya la tenía abierta, la comparte sin
    abrir un segundo dispositivo. Al pararlo se da de baja, y la webcam se
    libera solo si no queda nadie más mirando.
    """

    def __init__(self, camara, al_emitir, fps=15, interprete=None,
                 ruta_modelo=RUTA_MODELO, crear_detector=None):
        self.camara = camara
        self.al_emitir = al_emitir
        self.fps = fps
        self.interprete = interprete or InterpreteDeGestos()
        self.ruta_modelo = ruta_modelo
        # Inyectable para los tests: construir el detector de verdad exige
        # el modelo en disco y tarda un segundo largo.
        self._crear_detector = crear_detector or self._detector_mediapipe
        self._hilo = None
        self._parar = threading.Event()
        #: Se arma cuando el detector ya está creado y suscrito, o cuando el
        #: intento ha fallado. Sirve para que arrancar() pueda decir la
        #: verdad en vez de volver siempre con un "sí" optimista.
        self._resuelto = threading.Event()
        self.error = None

    @property
    def activo(self):
        return self._hilo is not None and self._hilo.is_alive()

    def arrancar(self, espera=8.0):
        """
        Enciende el bucle y ESPERA a saber si de verdad arrancó.

        Sin esta espera, arrancar() volvía siempre sin error porque el
        trabajo de verdad -cargar un modelo de 8 MB, abrir la cámara- pasa
        en el hilo. Si el modelo faltaba, KALIX anunciaba "gestos activados"
        y luego no hacía nada: el peor fallo posible, porque parece que los
        gestos no funcionan en vez de parecer que falta un fichero.

        Levanta la excepción de verdad si no pudo arrancar.
        """
        if self.activo:
            return
        self._parar.clear()
        self._resuelto.clear()
        self.error = None
        self.interprete.reiniciar()
        self._hilo = threading.Thread(target=self._bucle, name="gestos", daemon=True)
        self._hilo.start()

        if not self._resuelto.wait(timeout=espera):
            # Ni listo ni roto: la carga se está eternizando. Se deja
            # correr -puede acabar bien- pero se avisa de que no consta.
            _avisar_consola("[GESTOS] tardando en arrancar; sigo esperando en segundo plano.")
            return
        if self.error:
            raise RuntimeError(self.error)

    def parar(self):
        self._parar.set()
        hilo, self._hilo = self._hilo, None
        if hilo is not None and hilo.is_alive():
            hilo.join(timeout=3.0)
        # La baja va aquí y no en el hilo: si el hilo murió por una
        # excepción, la suscripción se quedaría colgada y la webcam tomada.
        try:
            self.camara.cancelar(CONSUMIDOR)
        except Exception:
            pass

    # -- las tripas ------------------------------------------------

    def _detector_mediapipe(self):
        import os
        if not os.path.exists(self.ruta_modelo):
            raise FileNotFoundError(
                f"No encuentro {self.ruta_modelo}. Bájalo con: "
                f"herramientas/probar_gestos.py --descargar")
        from mediapipe.tasks.python import BaseOptions
        from mediapipe.tasks.python import vision
        opciones = vision.GestureRecognizerOptions(
            base_options=BaseOptions(model_asset_path=self.ruta_modelo),
            running_mode=vision.RunningMode.VIDEO,
            num_hands=2,
        )
        return vision.GestureRecognizer.create_from_options(opciones)

    def _a_imagen(self, marco):
        import cv2
        import mediapipe as mp
        # Espejo: mover la mano a la derecha tiene que aumentar la x, o
        # deslizar a la derecha cambiaría a la pestaña anterior.
        rgb = cv2.cvtColor(cv2.flip(marco, 1), cv2.COLOR_BGR2RGB)
        return mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)

    def _bucle(self):
        detector = None
        try:
            detector = self._crear_detector()
            self.camara.suscribir(CONSUMIDOR, fps=self.fps)
            self._resuelto.set()   # ya hay detector y cámara: arrancó de verdad
            periodo = 1.0 / max(self.fps, 1)
            t0 = time.perf_counter()
            while not self._parar.is_set():
                marco = self.camara.ultimo_fotograma(espera=3.0, antiguedad_maxima=2.0)
                if marco is None:
                    self._parar.wait(timeout=periodo)
                    continue
                ahora = time.perf_counter()
                resultado = detector.recognize_for_video(
                    self._a_imagen(marco), int((ahora - t0) * 1000))
                for intencion in self.interprete.observar(
                        manos_desde_resultado(resultado), ahora):
                    self._avisar(intencion)
                self._parar.wait(timeout=periodo)
        except Exception as e:
            self.error = str(e)
            _avisar_consola(f"[GESTOS] ❌ {e}")
        finally:
            # Pase lo que pase, quien espere en arrancar() deja de esperar.
            self._resuelto.set()
            if detector is not None:
                try:
                    detector.close()
                except Exception:
                    pass
            try:
                self.camara.cancelar(CONSUMIDOR)
            except Exception:
                pass

    def _avisar(self, intencion):
        """
        Una intención emitida no puede tumbar el bucle.

        Si el manejador revienta -y está al otro lado de una señal de Qt,
        así que puede-, el hilo de gestos moriría con la cámara suscrita y
        el usuario se quedaría con los gestos apagados sin saber por qué.
        """
        try:
            self.al_emitir(intencion)
        except Exception as e:
            _avisar_consola(f"[GESTOS] la intención '{intencion}' falló: {e}")


def _avisar_consola(mensaje):
    """Imprime sin poder matar al hilo. Mismo motivo que en vision_engine."""
    try:
        print(mensaje)
    except Exception:
        pass
