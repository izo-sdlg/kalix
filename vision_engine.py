import os
import threading
import time # <--- NUEVO: Para pausar milisegundos
import mss
import mss.tools
import cv2
import easyocr
import numpy as np
import warnings
import urllib.request

import kalix_console  # noqa: F401

# Suprimimos alertas molestas de PyTorch en la consola
warnings.filterwarnings("ignore", category=UserWarning)

class VisionEngine:
    def __init__(self, precargar_ocr=True):
        self.temp_image_path = "kalix_vision_temp.png"
        self.cap = None
        self.cascade_path = "haarcascade_frontalface_default.xml"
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
        try:
            with mss.mss() as sct:
                if screen_index >= len(sct.monitors):
                    print(f"[Aviso KALIX] La pantalla {screen_index} no existe. Usando la principal.")
                    screen_index = 1
                monitor = sct.monitors[screen_index]
                sct_img = sct.grab(monitor)
                mss.tools.to_png(sct_img.rgb, sct_img.size, output=self.temp_image_path)
                return self.temp_image_path
        except Exception as e:
            print(f"[ERROR VISIÓN]: No se pudo capturar la pantalla. Detalles: {e}")
            return None

    def capturar_region(self, left, top, width, height, destino=None):
        """
        Captura solo un rectángulo de la pantalla (screen process de baja latencia).
        Mucho más rápido que capturar todo y recortar después: mss lee del
        framebuffer solo los píxeles pedidos.
        """
        ruta = destino or "kalix_region_temp.png"
        try:
            region = {"left": int(left), "top": int(top), "width": int(width), "height": int(height)}
            if region["width"] <= 0 or region["height"] <= 0:
                print("[ERROR VISIÓN]: La región pedida no tiene tamaño válido.")
                return None
            with mss.mss() as sct:
                imagen = sct.grab(region)
                mss.tools.to_png(imagen.rgb, imagen.size, output=ruta)
            return ruta
        except Exception as e:
            print(f"[ERROR VISIÓN]: No pude capturar la región: {e}")
            return None

    def clean_vision(self):
        if os.path.exists(self.temp_image_path):
            # OSError y no un except desnudo: este se tragaba el Ctrl+C y el
            # SystemExit, y borrar un temporal no es motivo para ignorar una
            # petición de apagado.
            try: os.remove(self.temp_image_path)
            except OSError: pass

    def read_screen(self, screen_index=1):
        img_path = self.capture_screen(screen_index)
        if not img_path: return "Error: No pude ver la pantalla."

        lector = self._get_reader()
        if lector is None:
            return "Error: el córtex de lectura no está disponible."

        print("[KALIX VISIÓN] Escaneando texto en la imagen...")
        resultados = lector.readtext(img_path, detail=0, paragraph=True)
        texto = "\n".join(resultados)
        self.clean_vision()
        return texto if texto.strip() else "No detecté ningún texto legible en la pantalla actual."

    def read_region(self, left, top, width, height):
        """OCR sobre un rectángulo concreto (ej. solo la barra de notificaciones)."""
        ruta = self.capturar_region(left, top, width, height)
        if not ruta:
            return "Error: No pude capturar esa región de la pantalla."

        lector = self._get_reader()
        if lector is None:
            return "Error: el córtex de lectura no está disponible."

        try:
            resultados = lector.readtext(ruta, detail=0, paragraph=True)
            texto = "\n".join(resultados)
            return texto if texto.strip() else "No detecté texto legible en esa región."
        finally:
            if os.path.exists(ruta):
                try: os.remove(ruta)
                except Exception: pass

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
    def start_camera(self):
        if self.cap is None or not self.cap.isOpened():
            self.cap = cv2.VideoCapture(0, cv2.CAP_DSHOW)
            # <--- NUEVO: Damos 1.5 segundos para que la cámara ajuste la exposición a la luz
            time.sleep(1.5)
    def stop_camera(self):
        if self.cap is not None and self.cap.isOpened():
            self.cap.release()
            self.cap = None

    def check_presence(self):
        try:
            if self.cap is None or not self.cap.isOpened():
                self.start_camera()

            # Vaciamos el buffer
            for _ in range(5):
                self.cap.grab()

            ret, frame = self.cap.read()
            if not ret: return False

            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            
            # <--- NUEVO: ECUALIZACIÓN DIGITAL --->
            # Balancea las luces y sombras forzando un contraste perfecto
            gray = cv2.equalizeHist(gray)
            
            # Buscamos con parámetros optimizados
            rostros = self.face_cascade.detectMultiScale(
                gray, 
                scaleFactor=1.1, 
                minNeighbors=4, 
                minSize=(60, 60) # Aumentamos el tamaño para evitar falsos positivos
            )
            return len(rostros) > 0

        except Exception as e:
            print(f"[ERROR CAMERA BUS]: {e}")
            return False