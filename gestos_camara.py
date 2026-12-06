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

La captura puede pedir 30 fps para servir siempre una imagen reciente al
puntero. El detector conserva su límite: la espera descuenta el tiempo ya
empleado en inferencia y dibujo, y no vuelve a procesar la misma captura.

Sobre el hilo
-------------
El bucle corre en su propio hilo y `al_emitir` se llama desde ahí. Quien lo
use tiene que reenviar a su hilo de interfaz lo que toque -en KALIX, con
una señal de Qt-: tocar widgets desde aquí revienta la aplicación. Es la
misma regla que ya documenta kalix_hotkeys.py.
"""
import threading
import time
from collections import deque

import kalix_console  # noqa: F401
from gestos_engine import InterpreteDeGestos, Mano
from kalix_paths import project_root

#: Nombre con el que los gestos figuran en la cámara compartida.
CONSUMIDOR = "gestos"

#: Dónde vive el modelo del clasificador. Lo baja la sonda:
#:     venv\\Scripts\\python.exe herramientas/probar_gestos.py --descargar
#:
#: Absoluta y no relativa a proposito: KALIX no siempre arranca desde la
#: carpeta del proyecto -un acceso directo, el ejecutable empaquetado-, y
#: una ruta relativa fallaria ahi con un "no encuentro el modelo" que
#: parece que falta el fichero cuando lo que falla es el directorio.
RUTA_MODELO = str(project_root() / "modelos" / "gesture_recognizer.task")


def manos_desde_resultado(resultado, tamano=None):
    """
    Traduce lo que devuelve MediaPipe a la lista de `Mano` del intérprete.

    Las coordenadas se conservan normalizadas para los deslizamientos.
    `tamano` (ancho, alto) permite medir el pellizco en la misma geometría
    de píxeles que la herramienta de calibración.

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
        manos.append(Mano([(p.x, p.y) for p in puntos], nombre, confianza, lado,
                          tamano=tamano))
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
                 ruta_modelo=RUTA_MODELO, crear_detector=None, al_fallar=None,
                 al_estado=None, al_puntero=None):
        self.camara = camara
        self.al_emitir = al_emitir
        self.al_fallar = al_fallar
        self.al_estado = al_estado
        self.al_puntero = al_puntero
        self._ultimo_estado = None
        self.fps = fps
        self.interprete = interprete or InterpreteDeGestos()
        self._modo_puntero = self.interprete.puntero_continuo
        self._revision_modo = 0
        self._sensibilidad_puntero = self.interprete.sensibilidad_puntero
        self._ver_camara = threading.Event()
        self._vista_lock = threading.Lock()
        self._vista = None
        self._ultima_vista = 0.
        self._muestras_rendimiento = deque(maxlen=90)
        self.ruta_modelo = ruta_modelo
        # Inyectable para los tests: construir el detector de verdad exige
        # el modelo en disco y tarda un segundo largo.
        self._crear_detector = crear_detector or self._detector_mediapipe
        self._hilo = None
        self._inicio_lock = threading.Lock()
        self._suscripcion_lock = threading.Lock()
        self._suscrito = False
        self._parar = threading.Event()
        #: Se arma cuando el detector ya recibió un fotograma, o cuando el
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
        with self._inicio_lock:
            if self.activo:
                if self.error or self._parar.is_set():
                    raise RuntimeError(self.error or "El bucle todavía se está deteniendo.")
            else:
                self._parar.clear()
                self._resuelto.clear()
                self.error = None
                self.interprete.reiniciar()
                self._ultimo_estado = None
                self._muestras_rendimiento.clear()
                self._hilo = threading.Thread(target=self._bucle, name="gestos", daemon=True)
                self._hilo.start()

        if not self._resuelto.wait(timeout=espera):
            self.error = "La cámara o el detector no estuvieron listos a tiempo."
            self._parar.set()
            raise RuntimeError(self.error)
        if self.error:
            raise RuntimeError(self.error)
        if self._parar.is_set():
            raise RuntimeError("La activación de gestos fue cancelada.")

    def parar(self):
        self._parar.set()
        self.tomar_vista(False)
        self._cancelar_suscripcion()
        hilo = self._hilo
        if hilo is not None and hilo.is_alive():
            hilo.join(timeout=3.0)
        if hilo is not None and not hilo.is_alive():
            self._hilo = None

    def _cancelar_suscripcion(self):
        # La baja ocurre una sola vez. Un finally tardío nunca puede quitar
        # la suscripción de un bucle que se haya vuelto a activar.
        with self._suscripcion_lock:
            if not self._suscrito:
                return
            self._suscrito = False
        try:
            self.camara.cancelar(CONSUMIDOR)
        except Exception:
            pass

    # -- las tripas ------------------------------------------------

    def cambiar_modo_puntero(self, activo):
        # La UI solo publica la solicitud. El hilo de cámara reinicia el
        # intérprete entre inferencias, sin mutar sus trazas desde otro hilo.
        self._modo_puntero = bool(activo)
        self._revision_modo += 1

    def cambiar_sensibilidad_puntero(self, sensibilidad):
        self._sensibilidad_puntero = max(.1, min(1., float(sensibilidad)))
        self._revision_modo += 1

    def tomar_vista(self, visible=True):
        if visible:
            self._ver_camara.set()
        else:
            self._ver_camara.clear()
        with self._vista_lock:
            vista, self._vista = (self._vista if visible else None), None
        return vista

    @property
    def rendimiento(self):
        muestras = list(self._muestras_rendimiento)
        if not muestras:
            return {}
        intervalo = muestras[-1][0] - muestras[0][0]
        return {"fps": round((len(muestras) - 1) / intervalo, 1) if intervalo > 0 else 0.,
                "inferencia_ms": round(1000 * sum(m[1] for m in muestras) / len(muestras), 1),
                "edad_ms": round(1000 * sum(m[2] for m in muestras) / len(muestras), 1)}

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
            with self._suscripcion_lock:
                if self._parar.is_set():
                    return
                # Mantener reciente el último marco sin duplicar la carga de
                # MediaPipe: captura hasta 30 fps, inferencia al límite elegido.
                fps_captura = max(30, self.fps) if self.interprete.puntero_continuo else self.fps
                self.camara.suscribir(CONSUMIDOR, fps=fps_captura)
                self._suscrito = True
            periodo = 1.0 / max(self.fps, 1)
            t0 = time.perf_counter()
            revision_aplicada = -1
            ultima_captura = None
            siguiente_ciclo = t0
            while not self._parar.is_set():
                inicio_ciclo = time.perf_counter()
                siguiente_ciclo += periodo
                if siguiente_ciclo < inicio_ciclo:
                    siguiente_ciclo = inicio_ciclo + periodo
                leer_con_sello = getattr(self.camara, "ultimo_fotograma_con_sello", None)
                if callable(leer_con_sello):
                    marco, sello = leer_con_sello(espera=.1, antiguedad_maxima=.25)
                else:
                    marco = self.camara.ultimo_fotograma(espera=.1, antiguedad_maxima=.25)
                    sello = inicio_ciclo
                error_camara = getattr(self.camara, "error", None)
                if error_camara:
                    raise RuntimeError(error_camara)
                if marco is None:
                    self.interprete.observar([], time.perf_counter())
                    self._notificar_estado("esperando_llave")
                    self._parar.wait(timeout=max(0., siguiente_ciclo - time.perf_counter()))
                    continue
                if sello == ultima_captura:
                    self._parar.wait(timeout=max(0., siguiente_ciclo - time.perf_counter()))
                    continue
                ultima_captura = sello
                ahora = time.perf_counter()
                revision = self._revision_modo
                if revision != revision_aplicada:
                    self.interprete.cambiar_modo_puntero(self._modo_puntero)
                    self.interprete.sensibilidad_puntero = self._sensibilidad_puntero
                    self.interprete._puntero.sensibilidad = self._sensibilidad_puntero
                    revision_aplicada = revision
                imagen = self._a_imagen(marco)
                inicio_inferencia = time.perf_counter()
                resultado = detector.recognize_for_video(imagen, int((ahora - t0) * 1000))
                fin_inferencia = time.perf_counter()
                self._muestras_rendimiento.append((fin_inferencia, fin_inferencia - inicio_inferencia,
                                                    max(0., fin_inferencia - sello)))
                manos = manos_desde_resultado(resultado, (marco.shape[1], marco.shape[0]))
                salida = self.interprete.observar(manos, sello)
                self._notificar_estado(self.interprete.diagnostico.get("estado", "esperando_llave"))
                self._resuelto.set()  # cámara E inferencia operativas
                if revision != self._revision_modo:
                    continue
                desplazamiento = self.interprete.diagnostico.get("puntero")
                if self.al_puntero and desplazamiento is not None and not self._parar.is_set():
                    try:
                        self.al_puntero(desplazamiento, sello, revision)
                    except Exception as e:
                        _avisar_consola(f"[GESTOS] No pude comunicar el puntero: {e}")
                for intencion in salida:
                    if self._parar.is_set():
                        break
                    self._avisar(intencion)
                if self._ver_camara.is_set() and ahora - self._ultima_vista >= .12:
                    try:
                        from gestos_vista import preparar_vista
                        vista = preparar_vista(marco, manos, self.interprete.diagnostico, salida)
                    except Exception as e:
                        # Un problema de dibujo no debe apagar los comandos.
                        vista = {"error": str(e)}
                    vista["t"] = ahora
                    vista["rendimiento"] = self.rendimiento
                    with self._vista_lock:
                        if self._ver_camara.is_set():
                            self._vista = vista
                    self._ultima_vista = ahora
                self._parar.wait(timeout=max(0., siguiente_ciclo - time.perf_counter()))
        except Exception as e:
            self.error = str(e)
            _avisar_consola(f"[GESTOS] ❌ {e}")
            if self._resuelto.is_set() and not self._parar.is_set() and self.al_fallar:
                try:
                    self.al_fallar(self.error)
                except Exception as aviso_error:
                    _avisar_consola(f"[GESTOS] No pude comunicar el fallo: {aviso_error}")
        finally:
            self.tomar_vista(False)
            # Pase lo que pase, quien espere en arrancar() deja de esperar.
            self._resuelto.set()
            if detector is not None:
                try:
                    detector.close()
                except Exception:
                    pass
            self._cancelar_suscripcion()
            self._notificar_estado("apagado")

    def _notificar_estado(self, estado):
        if estado == self._ultimo_estado:
            return
        self._ultimo_estado = estado
        if self.al_estado:
            try:
                self.al_estado(estado)
            except Exception as e:
                _avisar_consola(f"[GESTOS] No pude comunicar el estado: {e}")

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
