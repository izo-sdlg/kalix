import os
import threading
import tempfile
import time # <--- NUEVO: Para pausar milisegundos
import mss
import mss.tools
import cv2
import numpy as np
import warnings
import urllib.request

import kalix_console  # noqa: F401
from kalix_paths import project_root

# Suprimimos alertas molestas de PyTorch en la consola
warnings.filterwarnings("ignore", category=UserWarning)


def _avisar(mensaje):
    """
    Imprime sin poder matar a quien llama.

    kalix_console deja stdout en UTF-8 con errors="replace" al importarse,
    así que dentro de KALIX estos mensajes con emoji salen bien. Pero el
    hilo que los imprime es el DUEÑO ÚNICO de la webcam, y ahí la cuenta
    cambia: si un print revienta -stdout redirigido a una tubería en
    cp1252, capturado por pytest, cerrado en un empaquetado con
    pythonw.exe-, el hilo muere, la cámara se queda tomada y el centinela
    deja de ver sin que nadie se entere.

    Pasó de verdad al escribir los tests de esta clase, y de forma
    intermitente, que es la peor variante. Un diagnóstico no puede costar
    la vigilancia.
    """
    try:
        print(mensaje)
    except Exception:
        pass


class CamaraCompartida:
    """
    El dueño único de la webcam (PLAN_GESTOS.md, Fase 1).

    El problema que resuelve
    ------------------------
    Hasta ahora, quien quería la cámara la abría: VisionEngine hacía su
    `cv2.VideoCapture(0)` y el Modo Centinela la retenía mientras vigilaba.
    Eso funcionó porque el centinela era el único interesado.

    En Windows con DirectShow, dos consumidores NO pueden abrir la misma
    webcam. En cuanto un segundo módulo -el de gestos- pida fotogramas, uno
    de los dos se queda ciego, y cuál depende de quién arranque primero. Es
    el peor tipo de fallo: intermitente, silencioso y distinto en cada
    arranque.

    Aquí la cámara se abre una sola vez, en un hilo propio que va guardando
    el último fotograma. Los interesados se suscriben y leen. Se abre con el
    primero que llega y se cierra con el último que se va.

    Sobre la cadencia
    -----------------
    Cada suscriptor declara a cuántos fotogramas por segundo necesita mirar,
    y el hilo va al máximo pedido. El centinela mira cada tres segundos y le
    sobra con 5 fps; los gestos pedirán 15. Capturar siempre a 30 costaría
    un tercio de núcleo para que el centinela tire 89 de cada 90 fotogramas,
    y ese núcleo lo quieren Whisper y EasyOCR.

    De propina, esto borra un apaño: `check_presence()` hacía cinco `grab()`
    seguidos para vaciar el búfer de la cámara, porque entre lectura y
    lectura pasaban tres segundos y lo que salía era un fotograma viejo. Con
    un hilo drenando de continuo, el último fotograma siempre es reciente.

    Sobre `abrir`
    -------------
    El constructor acepta una función que devuelve el capturador. En
    producción no se toca; en los tests se le pasa una cámara de mentira,
    porque una suite que necesita una webcam conectada no se ejecuta en
    ningún sitio.
    """

    def __init__(self, indice=0, fps_minimo=5, calentamiento=1.5, abrir=None):
        self.indice = indice
        self.fps_minimo = fps_minimo
        self.calentamiento = calentamiento
        self._abrir = abrir or self._abrir_webcam

        self._consumidores = {}          # nombre -> fps que pide
        self._lock = threading.Lock()
        self._marco = None
        self._sello = 0.0                # cuándo se capturó el último
        self._sello_monotono = 0.0
        self._hilo = None
        self._parar = threading.Event()
        self._primero = threading.Event()  # se arma con el primer fotograma
        self.error = None

    # -- lo que ve quien lo usa ------------------------------------

    def suscribir(self, nombre, fps=None):
        """
        Apunta a un consumidor. Arranca la cámara si es el primero.

        Es idempotente a propósito: suscribirse dos veces con el mismo
        nombre actualiza los fps y no abre una segunda cámara. El centinela
        se puede activar y desactivar varias veces por sesión.
        """
        with self._lock:
            self._consumidores[nombre] = fps or self.fps_minimo
            arrancar = self._hilo is None or not self._hilo.is_alive()
            if arrancar:
                self._iniciar_captura()

    def _iniciar_captura(self):
        """Arranca una generación bajo _lock y con el capturador anterior liberado."""
        self._parar.clear()
        self._primero.clear()
        self.error = None
        self._hilo = threading.Thread(
            target=self._bucle, name="camara-compartida", daemon=True)
        self._hilo.start()

    def cancelar(self, nombre):
        """Da de baja a un consumidor. Suelta la cámara si era el último."""
        with self._lock:
            self._consumidores.pop(nombre, None)
            quedan = bool(self._consumidores)
            hilo = self._hilo
            if not quedan:
                # La decisión y la señal son atómicas frente a suscribir().
                self._parar.set()
        if quedan:
            return
        if hilo is not None and hilo.is_alive() and hilo is not threading.current_thread():
            # El hilo puede estar dentro de un read() bloqueante; se le da
            # margen para salir y soltar el dispositivo. Si no sale, es
            # demonio y no impide cerrar KALIX.
            hilo.join(timeout=3.0)
        # Solo el dueño de la captura limpia su estado al salir. Una baja
        # antigua nunca puede borrar el hilo de una nueva suscripción.

    def ultimo_fotograma(self, espera=3.0, antiguedad_maxima=None):
        """
        Devuelve una copia del último fotograma, o None.

        La copia no es paranoia: el hilo sobrescribe su fotograma mientras
        el consumidor todavía lo está mirando, y dos consumidores mirando el
        mismo array se pisarían si uno lo dibujara encima.

        `espera` cubre el arranque -abrir la webcam y esperar a que ajuste
        la exposición tarda un segundo y medio-, y `antiguedad_maxima`
        permite decir "si el último que tienes es de hace más de N segundos,
        prefiero None": un fotograma rancio es peor que ninguno para decidir
        si hay alguien delante.
        """
        marco, _ = self.ultimo_fotograma_con_sello(espera, antiguedad_maxima)
        return marco

    def ultimo_fotograma_con_sello(self, espera=3.0, antiguedad_maxima=None):
        """Copia y tiempo monotónico de la MISMA captura, bajo un solo bloqueo."""
        if not self._primero.wait(timeout=espera):
            return None, None
        with self._lock:
            if self._marco is None:
                return None, None
            if antiguedad_maxima is not None:
                if time.time() - self._sello > antiguedad_maxima:
                    return None, None
            return self._marco.copy(), self._sello_monotono

    @property
    def activa(self):
        return self._hilo is not None and self._hilo.is_alive()

    @property
    def suscriptores(self):
        with self._lock:
            return sorted(self._consumidores)

    @property
    def fps_objetivo(self):
        with self._lock:
            if not self._consumidores:
                return self.fps_minimo
            return max(self._consumidores.values())

    # -- las tripas ------------------------------------------------

    def _abrir_webcam(self):
        cap = cv2.VideoCapture(self.indice, cv2.CAP_DSHOW)
        # La cámara necesita ajustar la exposición antes de dar un
        # fotograma utilizable. Estaba en el start_camera original y se
        # conserva por el mismo motivo.
        if self.calentamiento:
            time.sleep(self.calentamiento)
        return cap

    def _bucle(self):
        cap = None
        try:
            cap = self._abrir()
            if cap is None or not cap.isOpened():
                self.error = f"No pude abrir la cámara {self.indice}."
                _avisar(f"[CÁMARA COMPARTIDA] ❌ {self.error}")
                return
            _avisar(f"[CÁMARA COMPARTIDA] 📷 Abierta para {', '.join(self.suscriptores)}.")
            fallos = 0
            siguiente_captura = time.perf_counter()
            periodo_anterior = None
            while not self._parar.is_set():
                inicio_captura = time.perf_counter()
                periodo = 1.0 / max(self.fps_objetivo, 1)
                siguiente_captura = (inicio_captura + periodo if periodo != periodo_anterior
                                     else siguiente_captura + periodo)
                if siguiente_captura < inicio_captura:
                    siguiente_captura = inicio_captura + periodo
                periodo_anterior = periodo
                leido, marco = cap.read()
                if not leido or marco is None:
                    # Un fotograma perdido pasa; una cámara desconectada no.
                    # Sin este contador, el bucle giraría para siempre
                    # sirviendo el mismo fotograma viejo y nadie se enteraría.
                    fallos += 1
                    if fallos >= 30:
                        self.error = "La cámara dejó de dar fotogramas."
                        _avisar(f"[CÁMARA COMPARTIDA] ❌ {self.error}")
                        break
                    time.sleep(0.05)
                    continue
                fallos = 0
                with self._lock:
                    self._marco = marco
                    self._sello = time.time()
                    self._sello_monotono = time.perf_counter()
                self._primero.set()
                self._parar.wait(timeout=max(0., siguiente_captura - time.perf_counter()))
        except Exception as e:
            self.error = str(e)
            _avisar(f"[CÁMARA COMPARTIDA] ❌ Error en el bucle: {e}")
        finally:
            # Pase lo que pase, el dispositivo se suelta: si esto no ocurre,
            # la webcam se queda tomada hasta que se cierre KALIX entero.
            if cap is not None:
                try:
                    cap.release()
                except Exception:
                    pass
            with self._lock:
                if self._hilo is threading.current_thread():
                    self._hilo = None
                    self._marco = None
                    self._sello = 0.0
                    self._primero.set()  # desbloquea también los errores de apertura
                    if self._consumidores and self._parar.is_set():
                        # Llegó otra alta durante read()/join(): se abre de
                        # nuevo después de release(), sin un segundo dueño.
                        self._iniciar_captura()
            _avisar("[CÁMARA COMPARTIDA] 📷 Liberada.")


class VisionEngine:
    def __init__(self, precargar_ocr=True, camara=None):
        self._captura_local = threading.local()
        # La webcam ya no se abre desde aquí: la posee el bus, que la
        # reparte entre el centinela y -a partir de la Fase 2- los gestos.
        # Construirlo no abre nada; el dispositivo se toca al suscribirse.
        self.camara = camara or CamaraCompartida()
        self.cascade_path = str(project_root() / "haarcascade_frontalface_default.xml")
        if not os.path.exists(self.cascade_path):
            print("[KALIX VISIÓN] Descargando modelo neuronal de rostros...")
            url = "https://raw.githubusercontent.com/opencv/opencv/master/data/haarcascades/haarcascade_frontalface_default.xml"
            urllib.request.urlretrieve(url, self.cascade_path)
        self.face_cascade = cv2.CascadeClassifier(self.cascade_path)

        # --- Carga del córtex de lectura (EasyOCR) ---
        # FIX #19 lo hacía en el constructor para que la primera lectura no
        # fuera lenta. El problema: VisionEngine se construye desde el hilo
        # principal, así que la GUI de KALIX se congelaba varios segundos al
        # arrancar mientras se cargaban los modelos de PyTorch.
        # Ahora se precarga IGUAL, pero en un hilo de fondo: la ventana aparece
        # al instante y _get_reader() espera con un lock si alguien pide leer
        # antes de que termine la carga. Se conserva el beneficio sin el bloqueo.
        self.reader = None
        self._reader_lock = threading.Lock()
        if precargar_ocr:
            threading.Thread(target=self._cargar_reader, daemon=True).start()

    def _cargar_reader(self):
        """Inicializa EasyOCR una sola vez, de forma segura entre hilos."""
        with self._reader_lock:
            if self.reader is not None:
                return self.reader
            print("[KALIX VISIÓN] Despertando el Córtex Visual de lectura (EasyOCR)...")
            try:
                # El import también carga PyTorch. Hazlo en el mismo hilo
                # de precarga que construye el lector.
                import easyocr

                self.reader = easyocr.Reader(['es', 'en'])
                print("[KALIX VISIÓN] ✅ Córtex Visual listo.")
            except Exception as e:
                print(f"[KALIX VISIÓN] ❌ No pude cargar EasyOCR: {e}")
            return self.reader

    def _get_reader(self):
        """Devuelve el lector OCR, esperando a que termine de cargar si hace falta."""
        if self.reader is None:
            self._cargar_reader()
        return self.reader

    # ==========================================
    # LECTURA DE PANTALLA (OCR & MULTI-MONITOR)
    # ==========================================
    def listar_monitores(self):
        """
        Devuelve [(indice, descripcion), ...] de las pantallas conectadas.
        El índice 0 de mss es la unión virtual de todas; las pantallas reales
        empiezan en 1, que es el criterio que usa el resto de KALIX.
        """
        try:
            with mss.mss() as sct:
                monitores = []
                for indice, m in enumerate(sct.monitors):
                    if indice == 0:
                        monitores.append((0, f"Todas las pantallas ({m['width']}x{m['height']})"))
                    else:
                        monitores.append((indice, f"Pantalla {indice} ({m['width']}x{m['height']})"))
                return monitores
        except Exception as e:
            print(f"[ERROR VISIÓN]: No pude listar monitores: {e}")
            return []

    def capture_screen(self, screen_index=1):
        ruta = None
        try:
            ruta = self._ruta_temporal("kalix_vision_")
            with mss.mss() as sct:
                if screen_index >= len(sct.monitors):
                    print(f"[Aviso KALIX] La pantalla {screen_index} no existe. Usando la principal.")
                    screen_index = 1
                monitor = sct.monitors[screen_index]
                sct_img = sct.grab(monitor)
                mss.tools.to_png(sct_img.rgb, sct_img.size, output=ruta)
                self._captura_local.ruta = ruta
                return ruta
        except Exception as e:
            if ruta:
                self.clean_vision(ruta)
            print(f"[ERROR VISIÓN]: No se pudo capturar la pantalla. Detalles: {e}")
            return None

    def capturar_region(self, left, top, width, height, destino=None):
        """
        Captura solo un rectángulo de la pantalla (screen process de baja latencia).
        Mucho más rápido que capturar todo y recortar después: mss lee del
        framebuffer solo los píxeles pedidos.
        """
        ruta = destino
        try:
            region = {"left": int(left), "top": int(top), "width": int(width), "height": int(height)}
            if region["width"] <= 0 or region["height"] <= 0:
                print("[ERROR VISIÓN]: La región pedida no tiene tamaño válido.")
                return None
            ruta = destino or self._ruta_temporal("kalix_region_")
            with mss.mss() as sct:
                imagen = sct.grab(region)
                mss.tools.to_png(imagen.rgb, imagen.size, output=ruta)
            return ruta
        except Exception as e:
            if destino is None and ruta:
                self.clean_vision(ruta)
            print(f"[ERROR VISIÓN]: No pude capturar la región: {e}")
            return None

    @staticmethod
    def _ruta_temporal(prefijo):
        descriptor, ruta = tempfile.mkstemp(prefix=prefijo, suffix=".png")
        os.close(descriptor)
        return ruta

    def clean_vision(self, ruta=None):
        # La llamada histórica sin argumento limpia la captura de ESTE hilo.
        # Los lectores siempre pasan su ruta, incluso si falla el OCR.
        ruta = ruta or getattr(self._captura_local, "ruta", None)
        if ruta and os.path.exists(ruta):
            # OSError y no un except desnudo: este se tragaba el Ctrl+C y el
            # SystemExit, y borrar un temporal no es motivo para ignorar una
            # petición de apagado.
            try: os.remove(ruta)
            except OSError: pass
        if ruta == getattr(self._captura_local, "ruta", None):
            self._captura_local.ruta = None

    def read_screen(self, screen_index=1):
        img_path = self.capture_screen(screen_index)
        if not img_path: return "Error: No pude ver la pantalla."

        try:
            lector = self._get_reader()
            if lector is None:
                return "Error: el córtex de lectura no está disponible."
            print("[KALIX VISIÓN] Escaneando texto en la imagen...")
            resultados = lector.readtext(img_path, detail=0, paragraph=True)
            texto = "\n".join(resultados)
            return texto if texto.strip() else "No detecté ningún texto legible en la pantalla actual."
        except Exception as e:
            return f"Error: no pude leer la pantalla: {e}"
        finally:
            self.clean_vision(img_path)

    def read_region(self, left, top, width, height):
        """OCR sobre un rectángulo concreto (ej. solo la barra de notificaciones)."""
        ruta = self.capturar_region(left, top, width, height)
        if not ruta:
            return "Error: No pude capturar esa región de la pantalla."

        try:
            lector = self._get_reader()
            if lector is None:
                return "Error: el córtex de lectura no está disponible."
            resultados = lector.readtext(ruta, detail=0, paragraph=True)
            texto = "\n".join(resultados)
            return texto if texto.strip() else "No detecté texto legible en esa región."
        except Exception as e:
            return f"Error: no pude leer la región: {e}"
        finally:
            self.clean_vision(ruta)

    # ==========================================
    # 🔄 DETECCIÓN DE CAMBIOS (BLIND READER CONTINUO)
    # ==========================================
    def firma_pantalla(self, screen_index=1, tamano=32):
        """
        Huella ligera del contenido de la pantalla.

        El OCR es carísimo (segundos por pasada). Para el lector continuo no
        podemos hacer OCR cada 2 segundos: en su lugar reducimos la pantalla a
        una miniatura en escala de grises de 32x32 y comparamos esas matrices.
        Comparar 1024 píxeles es instantáneo y basta para saber si vale la pena
        gastar un ciclo de OCR.
        """
        try:
            with mss.mss() as sct:
                if screen_index >= len(sct.monitors):
                    screen_index = 1
                captura = sct.grab(sct.monitors[screen_index])
                marco = np.array(captura)  # BGRA
                gris = cv2.cvtColor(marco, cv2.COLOR_BGRA2GRAY)
                return cv2.resize(gris, (tamano, tamano), interpolation=cv2.INTER_AREA)
        except Exception as e:
            print(f"[ERROR VISIÓN]: No pude generar la firma de pantalla: {e}")
            return None

    def pantalla_cambio(self, firma_previa, screen_index=1, umbral=12.0):
        """
        ¿Cambió la pantalla lo suficiente desde la última firma?
        Devuelve (hubo_cambio, firma_nueva).

        umbral es la diferencia media de brillo por píxel (0-255). Valores
        bajos detectan hasta el parpadeo del cursor; 12 ignora el ruido menor
        pero capta un cambio de ventana o de página.
        """
        firma_actual = self.firma_pantalla(screen_index)
        if firma_actual is None:
            return False, firma_previa
        if firma_previa is None:
            return True, firma_actual

        try:
            diferencia = cv2.absdiff(firma_previa, firma_actual)
            return float(np.mean(diferencia)) > umbral, firma_actual
        except Exception:
            return True, firma_actual

    # ==========================================
    # MODO CENTINELA (CAMERA BUS)
    # ==========================================
    # start_camera() y stop_camera() conservan su nombre y su firma a
    # propósito: kalix_neural las llama en tres sitios y el Modo Centinela
    # tiene que seguir comportándose exactamente igual que antes de la
    # Fase 1. Lo que cambia por debajo es quién es el dueño del
    # dispositivo, no lo que ve quien vigila.
    #: Nombre con el que el centinela figura en la cámara compartida.
    CONSUMIDOR_CENTINELA = "centinela"

    def start_camera(self):
        """Apunta al centinela como consumidor. La cámara la abre el bus."""
        self.camara.suscribir(self.CONSUMIDOR_CENTINELA, fps=5)

    def stop_camera(self):
        """Da de baja al centinela. Si era el último, se suelta la webcam."""
        self.camara.cancelar(self.CONSUMIDOR_CENTINELA)

    def check_presence(self):
        """
        ¿Hay alguien delante de la cámara?

        La detección es la misma de siempre -escala de grises, ecualizado
        de histograma y el cascade de rostros con los mismos parámetros-.
        Lo único que cambió es de dónde sale el fotograma: antes se leía
        del dispositivo aquí mismo, ahora lo sirve la cámara compartida.

        Ya no hacen falta los cinco grab() de vaciado: existían porque
        entre dos comprobaciones pasaban tres segundos y el búfer devolvía
        una imagen vieja. El hilo del bus drena de continuo.
        """
        try:
            if not self.camara.activa:
                self.start_camera()

            # Cinco segundos de antigüedad máxima: si el bus lleva más que
            # eso sin fotograma nuevo, la cámara tiene un problema y es
            # mejor decir "no sé" que decidir sobre una imagen rancia.
            frame = self.camara.ultimo_fotograma(antiguedad_maxima=5.0)
            if frame is None:
                return False

            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)

            # Balancea las luces y sombras forzando un contraste perfecto
            gray = cv2.equalizeHist(gray)

            rostros = self.face_cascade.detectMultiScale(
                gray,
                scaleFactor=1.1,
                minNeighbors=4,
                minSize=(60, 60)  # evita falsos positivos con manchas pequeñas
            )
            return len(rostros) > 0

        except Exception as e:
            print(f"[ERROR CAMERA BUS]: {e}")
            return False
